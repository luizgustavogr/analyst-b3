import type { CompanyImpact, ImpactEvent, ImpactFlag } from "../api/types";
import { COMPANIES } from "./companies";

/** Filing types the API measures (app/cvm/scope.py IMPACT_DOC_TYPES). */
export const IMPACT_DOC_TYPES = new Set(["Fato Relevante", "Press-release", "Relatório de Análise Gerencial"]);

/** What each warning means, said plainly next to the result. */
export const FLAG_LABELS: Record<ImpactFlag, { short: string; long: string }> = {
  corporate_action: {
    short: "possível desdobramento",
    long: "Um pregão da janela subiu ou caiu mais de 20%: costuma ser desdobramento, grupamento ou bonificação, não notícia.",
  },
  payouts_not_adjusted: {
    short: "proventos não descontados",
    long: "Sem dados de proventos: a queda no dia ex-dividendo aparece como reação.",
  },
  payouts_incomplete: {
    short: "proventos incompletos",
    long: "O histórico de proventos da fonte começa depois do início da janela: algum provento pode não ter sido descontado.",
  },
  overlapping_event: {
    short: "outro evento na janela",
    long: "Outro documento da empresa saiu a um pregão de distância: a reação mistura os dois.",
  },
  partial_window: {
    short: "janela em andamento",
    long: "A janela ainda não terminou: o resultado cobre menos pregões.",
  },
};

/** +3,12% (signed, Portuguese decimals). */
export function pct(value: number, digits = 2): string {
  const s = (Math.abs(value) * 100).toLocaleString("pt-BR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `${value < 0 ? "−" : "+"}${s}%`;
}

export function signed(value: number, digits = 2): string {
  const s = Math.abs(value).toLocaleString("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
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
