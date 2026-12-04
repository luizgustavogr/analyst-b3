import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { formatDateTime } from "../lib/format";

/** Gemini calls left today (free tier), so a 429 doesn't come as a surprise. */
export function UsageBadge() {
  const { data } = useQuery({ queryKey: ["usage"], queryFn: api.usage, refetchInterval: 30_000 });
  if (!data) return null;
  const left = Math.max(0, data.daily_limit - data.calls_today);
  const low = left < data.daily_limit * 0.1;
  return (
    <span
      className={`rounded-full px-3 py-1 text-xs ${low ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-600"}`}
      title={`Renova em ${formatDateTime(data.resets_at)}`}
    >
      {left} de {data.daily_limit} chamadas ao Gemini hoje
    </span>
  );
}
