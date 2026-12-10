import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { locale, pick } from "../i18n";
import { ops } from "../i18n/ops";
import { formatDateTime } from "../lib/format";

/** A headline number: label, value, one line of context. Failures carry an icon, not just red. */
export function StatTile({
  label,
  value,
  note,
  alert = false,
}: {
  label: string;
  value: number | string;
  note: string;
  alert?: boolean;
}) {
  return (
    <div className={`card border-t-2 p-4 ${alert ? "border-danger/40 border-t-danger" : "border-t-line-strong"}`}>
      <div className={`label flex items-center gap-1.5 ${alert ? "!text-danger" : ""}`}>
        {alert && (
          <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
            <path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 5v5m0 3h.01" strokeLinecap="round" />
          </svg>
        )}
        {label}
      </div>
      <div className={`num mt-2 text-3xl font-semibold tracking-tight ${alert ? "text-danger" : "text-ink"}`}>
        {typeof value === "number" ? value.toLocaleString(locale()) : value}
      </div>
      <div className="mt-1 text-xs text-faint">{note}</div>
    </div>
  );
}

/** Gemini calls left today, as a meter: teal, then amber under 25%, red under 10%. */
export function QuotaTile() {
  const { data } = useQuery({ queryKey: ["usage"], queryFn: api.usage, refetchInterval: 30_000 });
  const t = pick(ops).quota;
  if (!data) return <StatTile label={t.label} value="–" note={t.checking} />;
  const left = Math.max(0, data.daily_limit - data.calls_today);
  const share = left / data.daily_limit;
  const fill = share < 0.1 ? "var(--viz-failed)" : share < 0.25 ? "var(--viz-progress)" : "var(--viz-searchable)";
  return (
    <div className="card border-t-2 border-t-accent p-4" title={t.resets(formatDateTime(data.resets_at))}>
      <div className="label">{t.label}</div>
      <div className="num mt-2 text-3xl font-semibold tracking-tight text-ink">
        {left}
        <span className="text-base font-normal text-faint">/{data.daily_limit}</span>
      </div>
      <div
        className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-surface"
        role="meter"
        aria-label={t.meter}
        aria-valuemin={0}
        aria-valuemax={data.daily_limit}
        aria-valuenow={left}
      >
        <div className="h-full origin-left rounded-full" style={{ background: fill, transform: `scaleX(${share})` }} />
      </div>
    </div>
  );
}
