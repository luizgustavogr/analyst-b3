import { useState } from "react";
import { locale, pick } from "../i18n";
import { ops } from "../i18n/ops";
import { docTypeLabel } from "../lib/format";
import { groups, type StageGroup, type TypeSplit } from "../lib/pipeline";

// Series colors, validated with the dataviz checker in both themes (see index.css).
// "Parked" is the de-emphasis gray: it stays put on purpose, so it recedes.
const FILL: Record<StageGroup, string> = {
  searchable: "var(--viz-searchable)",
  progress: "var(--viz-progress)",
  parked: "var(--line-strong)",
  failed: "var(--viz-failed)",
};

const pct = (n: number, total: number) =>
  `${((n / total) * 100).toLocaleString(locale(), { maximumFractionDigits: 1 })}%`;

export function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-muted" aria-label={pick(ops).chart.legend}>
      {groups().map((g) => (
        <li key={g.key} className="flex items-center gap-1.5" title={g.hint}>
          <span aria-hidden className="size-2.5 rounded-full" style={{ background: FILL[g.key] }} />
          {g.label}
        </li>
      ))}
    </ul>
  );
}

/** A thin segmented bar: how one document type splits across the four groups. */
function SplitBar({ row }: { row: TypeSplit }) {
  const [hover, setHover] = useState<StageGroup | null>(null);
  const parts = groups().filter((g) => row[g.key] > 0);
  const shown = hover ? groups().find((g) => g.key === hover)! : null;
  // Center of the hovered part, as a share of the bar, so the tooltip sits above it.
  let before = 0;
  for (const g of parts) {
    if (g.key === hover) break;
    before += row[g.key];
  }
  const center = shown ? ((before + row[shown.key] / 2) / row.total) * 100 : 0;
  return (
    <div className="relative">
      <div
        role="img"
        aria-label={`${docTypeLabel(row.docType)}: ${parts.map((g) => `${g.label} ${row[g.key]}`).join(", ")}`}
        className="flex h-2 gap-[2px] overflow-hidden rounded-full"
      >
        {parts.map((g) => (
          <span
            key={g.key}
            tabIndex={0}
            onMouseEnter={() => setHover(g.key)}
            onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(g.key)}
            onBlur={() => setHover(null)}
            className="min-w-1 outline-offset-2 transition-opacity duration-150"
            style={{
              flex: `${row[g.key]} 1 0`,
              background: FILL[g.key],
              opacity: hover && hover !== g.key ? 0.45 : 1,
            }}
          />
        ))}
      </div>
      {shown && (
        <div
          role="tooltip"
          className="card pointer-events-none absolute -top-2 z-10 -translate-y-full w-60 px-3 py-2 text-xs shadow-[0_8px_24px_var(--shadow)]"
          style={{ left: `clamp(0px, calc(${center}% - 7.5rem), calc(100% - 15rem))` }}
        >
          <span className="font-medium text-ink">{shown.label}</span>
          <span className="ml-3 text-ink tabular-nums">{row[shown.key]}</span>
          <span className="ml-1.5 text-muted tabular-nums">({pct(row[shown.key], row.total)})</span>
          <div className="mt-0.5 text-faint">{shown.hint}</div>
        </div>
      )}
    </div>
  );
}

export function PipelineChart({ types }: { types: TypeSplit[] }) {
  return (
    <ul className="space-y-5">
      {types.map((row) => (
        <li key={row.docType}>
          <div className="mb-2 flex items-baseline justify-between gap-4 text-sm">
            <span className="text-ink">{docTypeLabel(row.docType)}</span>
            <span className="shrink-0 text-muted tabular-nums">
              <span className="text-ink">{row.searchable}</span> {pick(ops).chart.searchableOf(row.total)}
            </span>
          </div>
          <SplitBar row={row} />
        </li>
      ))}
    </ul>
  );
}
