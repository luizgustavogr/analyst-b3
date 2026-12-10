import { Fragment } from "react";
import { pick } from "../i18n";
import { answer } from "../i18n/answer";
import { jumpToCitation } from "../lib/citations";

const MARKER = /\[([PFMCIRE]\d+)\]/g;

/**
 * The answer with each citation marker ([F1], [P2]...) turned into a button that
 * jumps to its source. Markers that name no known source stay as plain text.
 */
export function AnswerText({ text, ids }: { text: string; ids: Set<string> }) {
  const parts = text.split(MARKER);
  return (
    <p className="text-[1.0625rem] leading-relaxed whitespace-pre-line text-ink">
      {parts.map((part, i) => {
        if (i % 2 === 0) return <Fragment key={i}>{part}</Fragment>;
        if (!ids.has(part)) return <Fragment key={i}>[{part}]</Fragment>;
        return (
          <button
            key={i}
            type="button"
            onClick={() => jumpToCitation(part)}
            aria-label={pick(answer).seeSource(part)}
            className="num mx-0.5 inline-flex -translate-y-px items-center rounded-sm bg-accent-soft px-1 align-baseline text-[0.72rem] font-medium text-accent transition-colors duration-150 hover:bg-accent hover:text-accent-ink"
          >
            {part}
          </button>
        );
      })}
    </p>
  );
}
