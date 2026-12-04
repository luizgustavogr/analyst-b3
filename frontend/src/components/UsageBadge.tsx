import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { formatDateTime } from "../lib/format";

/** Gemini calls left today (free tier), so a 429 doesn't come as a surprise. */
export function UsageBadge() {
  const { data } = useQuery({ queryKey: ["usage"], queryFn: api.usage, refetchInterval: 30_000 });
  if (!data) return null;
  const left = Math.max(0, data.daily_limit - data.calls_today);
  const share = left / data.daily_limit;
  const low = share < 0.1;
  return (
    <div
      // Hidden on phones: four tabs need the room; the Operação page shows the quota.
      className="hidden items-center gap-2.5 text-xs text-muted sm:flex"
      title={`Chamadas ao Gemini restantes hoje (plano gratuito). Renova em ${formatDateTime(data.resets_at)}.`}
    >
      <span className="hidden sm:inline">Gemini hoje</span>
      <span
        className="hidden h-1.5 w-16 overflow-hidden rounded-full bg-surface sm:block"
        role="meter"
        aria-label="Chamadas ao Gemini restantes hoje"
        aria-valuemin={0}
        aria-valuemax={data.daily_limit}
        aria-valuenow={left}
      >
        <span
          className={`block h-full origin-left rounded-full ${low ? "bg-warn" : "bg-accent"}`}
          style={{ transform: `scaleX(${share})` }}
        />
      </span>
      <span className={`num ${low ? "text-warn" : "text-ink"}`}>
        {left}
        <span className="text-faint">/{data.daily_limit}</span>
      </span>
    </div>
  );
}
