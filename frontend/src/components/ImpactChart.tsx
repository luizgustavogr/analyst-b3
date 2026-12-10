import { useState } from "react";
import type { ImpactPathPoint } from "../api/types";
import { formatDate } from "../lib/format";
import { pct } from "../lib/impact";
import { useWidth } from "../lib/useWidth";
import { pick } from "../i18n";
import { impact } from "../i18n/impact";

// Plot geometry in CSS pixels. The width follows the container, so labels keep
// their real size on a phone instead of shrinking with a scaled viewBox.
const H = 232;
const M = { top: 22, right: 8, bottom: 30, left: 48 };
const PLOT_H = H - M.top - M.bottom;

const STEPS = [0.0025, 0.005, 0.01, 0.02, 0.025, 0.05, 0.1, 0.2];

/** Tick step so the larger side gets at most 3 gridlines. */
function niceStep(maxAbs: number): number {
  return STEPS.find((s) => maxAbs / s <= 3) ?? 0.5;
}

/** A bar with its far end rounded (4px) and its base square on the zero line. */
function barPath(x: number, w: number, y0: number, y1: number): string {
  const h = Math.abs(y1 - y0);
  const r = Math.min(4, h, w / 2);
  if (y1 < y0) {
    // Upward bar: top corners rounded.
    return `M${x},${y0} V${y1 + r} Q${x},${y1} ${x + r},${y1} H${x + w - r} Q${x + w},${y1} ${x + w},${y1 + r} V${y0} Z`;
  }
  return `M${x},${y0} V${y1 - r} Q${x},${y1} ${x + r},${y1} H${x + w - r} Q${x + w},${y1} ${x + w},${y1 - r} V${y0} Z`;
}

/** Daily abnormal returns around a filing: above the line = better than the market model expected. */
export function ImpactChart({ path, window }: { path: ImpactPathPoint[]; window: [number, number] }) {
  const [hover, setHover] = useState<number | null>(null);
  const [box, W] = useWidth<HTMLDivElement>();
  if (!path.length) return null;
  const PLOT_W = W - M.left - M.right;

  const first = path[0].offset;
  const last = path[path.length - 1].offset;
  const slots = last - first + 1;
  const slotW = PLOT_W / slots;
  const barW = Math.min(26, slotW * 0.62);
  const maxAbs = Math.max(...path.map((p) => Math.abs(p.abnormal_return)), 0.005);
  const step = niceStep(maxAbs);
  const top = Math.ceil(maxAbs / step) * step;
  const y = (v: number) => M.top + ((top - v) / (2 * top)) * PLOT_H;
  const xOf = (offset: number) => M.left + (offset - first) * slotW;
  const ticks: number[] = [];
  for (let v = -top; v <= top + 1e-9; v += step) ticks.push(Math.round(v / step) * step);

  const shown = hover === null ? null : path[hover];
  const [wFirst, wLast] = window;
  const t = pick(impact).chart;

  return (
    <figure className="space-y-3">
      <div className="relative" ref={box}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="block h-auto w-full"
          role="img"
          aria-label={t.label(first, last)}
          onMouseLeave={() => setHover(null)}
        >
          {/* The CAR window, behind everything. */}
          <rect
            x={xOf(wFirst)}
            y={M.top}
            width={(wLast - wFirst + 1) * slotW}
            height={PLOT_H}
            fill="var(--accent-soft)"
            opacity={0.55}
          />
          <text
            x={xOf(wFirst) + ((wLast - wFirst + 1) * slotW) / 2}
            y={M.top - 8}
            textAnchor="middle"
            className="fill-[var(--muted)] font-mono text-[10px] tracking-[0.06em] uppercase"
          >
            janela do CAR
          </text>

          {ticks.map((v) => (
            <g key={v}>
              <line
                x1={M.left}
                x2={W - M.right}
                y1={y(v)}
                y2={y(v)}
                stroke={v === 0 ? "var(--line-strong)" : "var(--line)"}
                strokeWidth={v === 0 ? 1.25 : 1}
                strokeDasharray={v === 0 ? undefined : "2 4"}
              />
              <text x={M.left - 8} y={y(v) + 3.5} textAnchor="end" className="num fill-[var(--faint)] text-[10.5px]">
                {v === 0 ? "0" : pct(v, step < 0.01 ? 2 : 1)}
              </text>
            </g>
          ))}

          {path.map((p, i) => {
            const cx = xOf(p.offset) + slotW / 2;
            const up = p.abnormal_return >= 0;
            const dim = hover !== null && hover !== i;
            return (
              <g key={p.offset}>
                <path
                  d={barPath(cx - barW / 2, barW, y(0), y(p.abnormal_return))}
                  fill={up ? "var(--viz-up)" : "var(--viz-down)"}
                  opacity={dim ? 0.4 : 1}
                  className="transition-opacity duration-150"
                />
                {(p.offset === 0 || p.offset % 5 === 0) && (
                  <text
                    x={cx}
                    y={H - 10}
                    textAnchor="middle"
                    className={`num text-[10.5px] ${p.offset === 0 ? "fill-[var(--ink)] font-semibold" : "fill-[var(--faint)]"}`}
                  >
                    {p.offset === 0 ? "dia 0" : p.offset > 0 ? `+${p.offset}` : p.offset}
                  </text>
                )}
                {/* The whole column is the hover/focus target, not just the bar. */}
                <rect
                  x={xOf(p.offset)}
                  y={M.top}
                  width={slotW}
                  height={PLOT_H}
                  fill="transparent"
                  tabIndex={0}
                  aria-label={t.point(p.offset, formatDate(p.session), pct(p.abnormal_return))}
                  onMouseEnter={() => setHover(i)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                  className="outline-none"
                />
              </g>
            );
          })}
        </svg>

        {shown && (
          <div
            className="pointer-events-none absolute top-0 z-10 -translate-x-1/2 border border-line-strong bg-panel px-2.5 py-1.5 text-xs shadow-lg"
            style={{ left: `${((xOf(shown.offset) + slotW / 2) / W) * 100}%` }}
            role="status"
          >
            <div className="label">
              {t.session} {shown.offset > 0 ? `+${shown.offset}` : shown.offset} · {formatDate(shown.session)}
            </div>
            <div className="num mt-0.5 font-semibold text-ink">{pct(shown.abnormal_return)}</div>
          </div>
        )}
      </div>

      <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-muted">
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-full" style={{ background: "var(--viz-up)" }} />
          {t.above}
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-full" style={{ background: "var(--viz-down)" }} />
          {t.below}
        </span>
        <details className="ml-auto">
          <summary className="link cursor-pointer text-muted">{t.table}</summary>
          <table className="num mt-2 w-full text-left">
            <thead>
              <tr className="label">
                <th className="pr-4 font-normal">{t.sessionHead}</th>
                <th className="pr-4 font-normal">{t.date}</th>
                <th className="text-right font-normal">{t.abnormal}</th>
              </tr>
            </thead>
            <tbody>
              {path.map((p) => (
                <tr key={p.offset} className="text-ink">
                  <td className="pr-4">{p.offset > 0 ? `+${p.offset}` : p.offset}</td>
                  <td className="pr-4">{formatDate(p.session)}</td>
                  <td className="text-right">{pct(p.abnormal_return)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </figcaption>
    </figure>
  );
}
