import { useEffect, useState } from "react";
import type { AgentResult } from "../api/types";
import { pick } from "../i18n";
import { answer as texts } from "../i18n/answer";
import { metricLabel, seconds } from "../lib/format";
import { type TimedStep, buildTimeline } from "../lib/timeline";
import { AnswerCard, type Readout, SourceSection } from "./AskAnswer";
import { AgentCitations } from "./Citations";
import { AnswerSkeleton } from "./Skeleton";

function useNow(active: boolean) {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(performance.now()), 200);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

export function AgentRun({
  startedAt,
  steps,
  result,
  finishedAt,
}: {
  startedAt: number;
  steps: TimedStep[];
  result: AgentResult | null;
  finishedAt: number | null;
}) {
  const items = buildTimeline(startedAt, steps, finishedAt);
  const running = finishedAt === null;
  const now = useNow(running);
  const t = pick(texts).agent;

  return (
    <section className="space-y-6">
      <div className="card">
      <div className="card-head">
        <span className="label text-ink">{t.run}</span>
        <span className="label flex items-center gap-2">
          {running ? (
            <>
              <span className="text-accent">{t.running}</span>
              <span className="caret" aria-hidden />
            </>
          ) : (
            <span className="text-pos">{t.done} · {seconds((finishedAt ?? now) - startedAt)}</span>
          )}
        </span>
      </div>
      <ol aria-label={t.steps} className="px-5 py-4">
        {items.map((it, i) => {
          const done = it.end !== undefined;
          const last = i === items.length - 1;
          return (
            <li key={it.key} className="relative flex gap-3 pb-4 last:pb-0">
              {!last && <span aria-hidden className="absolute top-7 bottom-1 left-[13px] w-px bg-line" />}
              <span
                className={`relative z-10 grid size-7 shrink-0 place-items-center border ${
                  done ? "border-accent/40 bg-accent-soft text-accent" : "border-line bg-surface"
                }`}
              >
                {done ? <Icon name={(it.icon in ICONS ? it.icon : "read") as IconName} /> : <span className="spinner" aria-label={t.inProgress} />}
              </span>
              <div className="min-w-0 flex-1 pt-1">
                <div className="flex items-baseline justify-between gap-3">
                  <span className={`text-sm font-medium ${done ? "text-ink" : "text-accent"}`}>{it.label}</span>
                  <span className="num shrink-0 text-xs text-faint">
                    {seconds((it.end ?? now) - it.start)}
                  </span>
                </div>
                {it.detail && <div className="num mt-0.5 truncate text-xs text-muted">{it.detail}</div>}
                {it.summary && <div className="mt-0.5 truncate text-xs text-faint">{it.summary}</div>}
              </div>
            </li>
          );
        })}
      </ol>
      </div>

      {running && !result && (
        <AnswerSkeleton label={steps.some((s) => s.type === "answering") ? t.writing : t.working} sources={1} />
      )}
      {result && (
        <>
          <AnswerCard
            found={result.found}
            grounded={result.grounded}
            meta={`${seconds(result.elapsed_ms)} · ${t.llmCalls(result.llm_calls)}`}
            answer={result.answer}
            ids={new Set(result.citations.map((c) => c.id))}
            hero={agentReadout(result)}
          >
            {result.disclaimers.map((d) => (
              <p key={d} className="mt-4 border-t border-line pt-3 text-xs text-faint">
                {d}
              </p>
            ))}
          </AnswerCard>
          {result.citations.length > 0 && (
            <SourceSection title={t.sources}>
              <AgentCitations citations={result.citations} />
            </SourceSection>
          )}
        </>
      )}
    </section>
  );
}

/** The agent's headline number: its first cited fact, if it cited one. */
function agentReadout(result: AgentResult): Readout | null {
  const c = result.found ? result.citations.find((x) => x.kind === "fact") : undefined;
  if (!c) return null;
  const d = c.data as { metric?: string; value?: string; period?: string; derived?: boolean; ticker?: string };
  if (!d.value) return null;
  const what = metricLabel(String(d.metric ?? ""));
  return {
    id: c.id,
    label: d.ticker ? `${d.ticker} · ${what}` : what,
    value: String(d.value),
    period: String(d.period ?? ""),
    derived: Boolean(d.derived),
  };
}

// Small stroke icons, one per tool (24px grid, drawn at 14px).
const ICONS = {
  read: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 5v4m0 4h.01",
  buscar_documentos: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6",
  metricas_cvm: "M4 20V10m6 10V4m6 16v-7m4 7H2",
  dados_mercado: "M3 17l6-6 4 4 8-8M15 7h6v6",
  calculadora: "M6 3h12v18H6zM9 7h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01",
  answer: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
} as const;
type IconName = keyof typeof ICONS;

function Icon({ name }: { name: IconName }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className="size-3.5"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={ICONS[name]} />
    </svg>
  );
}
