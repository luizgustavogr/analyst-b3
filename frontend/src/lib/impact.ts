import type { CompanyImpact, ImpactEvent, ImpactFlag } from "../api/types";
import { locale, pick } from "../i18n";
import { common } from "../i18n/common";
import { COMPANIES } from "./companies";

/** Filing types the API measures (app/cvm/scope.py IMPACT_DOC_TYPES). */
export const IMPACT_DOC_TYPES = new Set(["Fato Relevante", "Press-release", "Relatório de Análise Gerencial"]);

/** What each warning means, said plainly next to the result. */
export function flagLabels(): Record<ImpactFlag, { short: string; long: string }> {
  return pick(common).impactFlags;
}

/** +3,12% in Portuguese, +3.12% in English (signed). */
export function pct(value: number, digits = 2): string {
  const s = (Math.abs(value) * 100).toLocaleString(locale(), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `${value < 0 ? "−" : "+"}${s}%`;
}

export function signed(value: number, digits = 2): string {
  const s = Math.abs(value).toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${value < 0 ? "−" : "+"}${s}`;
}

/** The covered ticker whose prices are measured for a company ticker (PETR3 -> PETR4). */
export function quoteTicker(ticker: string): string | null {
  const root = ticker.slice(0, 4).toUpperCase();
  return COMPANIES.find((c) => c.ticker.startsWith(root))?.ticker ?? null;
}

export function eventOfDocument(impact: CompanyImpact | undefined, documentId: number): ImpactEvent | undefined {
  return impact?.events.find((e) => e.documents.some((d) => d.id === documentId));
}

export function impactLink(ticker: string, deliveredOn?: string): string {
  const params = new URLSearchParams({ empresa: ticker });
  if (deliveredOn) params.set("evento", deliveredOn);
  return `/impacto?${params.toString()}`;
}
