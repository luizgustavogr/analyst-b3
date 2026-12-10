import { locale, pick } from "../i18n";
import { common } from "../i18n/common";

// Labels and formatting in the interface language (see src/i18n).

export function toolLabel(tool: string): string {
  return pick(common).tools[tool] ?? tool;
}

export function describeArgs(tool: string, args: Record<string, unknown>): string {
  if (tool === "calculadora") return String(args.expressao ?? "");
  if (tool === "dados_mercado") return `${args.empresa_ou_ticker} · ${args.tipo}`;
  if (tool === "impacto_evento") return [args.empresa_ou_ticker, args.data, args.assunto].filter(Boolean).join(" · ");
  if (tool === "rede_mercado") {
    const others = Array.isArray(args.comparar_com) ? args.comparar_com.join(", ") : "";
    return [args.ativo, others && `vs ${others}`].filter(Boolean).join(" · ");
  }
  if (tool === "caminho_contagio") return `${args.origem} → ${args.destino}`;
  if (tool === "evento_macro") return [args.tipo, args.data, args.ativo].filter(Boolean).join(" · ") || pick(common).recentEvents;
  if (tool === "metricas_cvm") {
    const metrics = Array.isArray(args.metricas) ? args.metricas.join(", ") : "";
    return [args.empresa, metrics, args.periodo].filter(Boolean).join(" · ");
  }
  return [args.consulta, args.empresa, args.periodo].filter(Boolean).join(" · ");
}

/** 30/09/2026 in Portuguese; Sep 30, 2026 in English (never an ambiguous 09/30). */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  if (locale() === "pt-BR") return `${day}/${month}/${year}`;
  return new Date(Date.UTC(+year, +month - 1, +day)).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" });
}

export function seconds(ms: number): string {
  return `${(ms / 1000).toLocaleString(locale(), { maximumFractionDigits: 1 })} s`;
}

export function statusLabels(): Record<string, string> {
  return pick(common).status;
}

/** Labels for the counters a collection job reports (backend/app/workers/collect.py). */
export function jobResultLabels(): Record<string, string> {
  return pick(common).jobResults;
}

/** CVM's document type in the reader's language (unknown types as CVM names them). */
export function docTypeLabel(docType: string): string {
  return pick(common).docTypes[docType] ?? docType;
}

/** A metric of the catalog (lucro_liquido_controladores) as words. */
export function metricLabel(name: string): string {
  return pick(common).metrics[name] ?? name.replaceAll("_", " ");
}

/** "2026-09-30" -> "3T26" (Portuguese) or "3Q26" (English): the quarter a period ends. */
export function quarter(iso: string): string {
  const [year, month] = iso.slice(0, 7).split("-");
  return `${Math.ceil(Number(month) / 3)}${pick(common).quarterLetter}${year.slice(2)}`;
}

/** "há 5 minutos" / "5 minutes ago", "ontem" / "yesterday"; older than a month: the date. */
export function ago(iso: string, now = Date.now()): string {
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  const abs = Math.abs(seconds);
  const relative = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
  if (abs < 60) return pick(common).now;
  if (abs < 3600) return relative.format(Math.round(seconds / 60), "minute");
  if (abs < 86_400) return relative.format(Math.round(seconds / 3600), "hour");
  if (abs < 30 * 86_400) return relative.format(Math.round(seconds / 86_400), "day");
  return formatDate(iso);
}
