import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api/client";
import { pick } from "../i18n";
import { answer } from "../i18n/answer";
import { eventOfDocument, flagLabels, IMPACT_DOC_TYPES, impactLink, pct, quoteTicker, signed } from "../lib/impact";

/**
 * On a cited material fact or earnings release: how the price reacted to it.
 * Uses the same cached GET /impact/{ticker} as the Impacto page, one request per
 * company; nothing shows while it loads or when the filing was not measured.
 */
export function ImpactBadge({ ticker, documentId, docType }: { ticker: string; documentId: number; docType: string }) {
  const quote = quoteTicker(ticker);
  const measured = quote !== null && IMPACT_DOC_TYPES.has(docType);
  const impact = useQuery({
    queryKey: ["impact", quote],
    queryFn: () => api.impact(quote!),
    enabled: measured,
    staleTime: 10 * 60_000,
  });
  const event = eventOfDocument(impact.data, documentId);
  const s = event?.study;
  if (!measured || !event || !s) return null;

  const t = pick(answer).impactBadge;
  const warning = s.flags.map((f) => flagLabels()[f].short).join(", ");
  return (
    <Link
      to={impactLink(quote, event.delivered_on)}
      title={t.title(quote, warning)}
      className={`num mt-3 inline-flex items-center gap-2 border px-2 py-0.5 text-xs transition-colors duration-150 hover:border-accent ${
        s.significant ? "border-accent/50 bg-accent-soft text-ink" : "border-line text-muted"
      }`}
    >
      <span aria-hidden style={{ color: s.car >= 0 ? "var(--viz-up)" : "var(--viz-down)" }}>
        {s.car >= 0 ? "▲" : "▼"}
      </span>
      <span>
        {t.reaction} {pct(s.car, 1)} · z {signed(s.z, 1)}
        {s.significant ? t.significant : ""}
        {warning ? " · ⚠" : ""}
      </span>
    </Link>
  );
}
