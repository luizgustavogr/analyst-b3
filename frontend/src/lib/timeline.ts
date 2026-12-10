import type { AgentEvent } from "../api/types";
import { pick } from "../i18n";
import { common } from "../i18n/common";
import { describeArgs, toolLabel } from "./format";

/** A streamed event and when it reached the browser (performance.now()). */
export type TimedStep = Extract<AgentEvent, { type: "step" | "tool_result" | "answering" }> & {
  at: number;
};

export type TimelineItem = {
  key: string;
  icon: string; // the tool name, or "read" / "answer"
  label: string;
  detail?: string;
  summary?: string;
  start: number;
  end?: number;
};

/**
 * Turns the event stream into timeline rows, so every second of the run shows up:
 * the model reading the question, one row per tool call (closed by its result), the
 * model reading the results before its next move, and the writing of the answer.
 *
 * The model's own time sits *between* events: after the last tool result it thinks,
 * then either calls more tools or writes the answer (the "answering" event only comes
 * once the answer is written).
 */
export function buildTimeline(
  startedAt: number,
  steps: TimedStep[],
  finishedAt: number | null,
): TimelineItem[] {
  const t = pick(common).timeline;
  const items: TimelineItem[] = [
    { key: "read", icon: "read", label: t.reading, start: startedAt },
  ];
  // Start of the model's current thinking turn, while no row is open for it yet.
  let thinkingSince: number | null = null;
  const closeThinking = (at: number) => {
    const last = items.at(-1)!;
    if (last.key === "read" && last.end === undefined) last.end = at;
    if (thinkingSince !== null) {
      items.push({
        key: `think-${items.length}`,
        icon: "read",
        label: t.thinking,
        start: thinkingSince,
        end: at,
      });
      thinkingSince = null;
    }
  };

  steps.forEach((s, i) => {
    if (s.type === "step") {
      closeThinking(s.at);
      items.push({
        key: `step-${i}`,
        icon: s.tool,
        label: toolLabel(s.tool),
        detail: describeArgs(s.tool, s.args),
        start: s.at,
      });
    } else if (s.type === "tool_result") {
      const open = items.find((it) => it.key.startsWith("step-") && it.end === undefined && it.icon === s.tool);
      if (open) {
        open.end = s.at;
        open.summary = s.summary;
      }
      // Once every tool answered, the model is thinking again.
      if (!items.some((it) => it.key.startsWith("step-") && it.end === undefined)) thinkingSince = s.at;
    } else {
      // The answer was being written since the model's last turn began.
      const since = thinkingSince ?? s.at;
      thinkingSince = null;
      const last = items.at(-1)!;
      if (last.key === "read" && last.end === undefined) last.end = since;
      items.push({ key: "answer", icon: "answer", label: t.writing, start: since, end: s.at });
    }
  });

  // Still running: show the model's current turn as an open row.
  if (thinkingSince !== null && finishedAt === null) {
    items.push({ key: "think-open", icon: "read", label: t.thinking, start: thinkingSince });
  }
  if (finishedAt !== null) for (const it of items) it.end ??= finishedAt;
  return items;
}
