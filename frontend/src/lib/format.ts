// Labels and formatting in Portuguese, the language of the questions and documents.

const TOOL_LABELS: Record<string, string> = {
  buscar_documentos: "Buscando nos documentos",
  metricas_cvm: "Consultando números da CVM",
  dados_mercado: "Consultando dados de mercado",
  impacto_evento: "Medindo a reação do preço",
  rede_mercado: "Consultando a rede do mercado",
  caminho_contagio: "Traçando o caminho de contágio",
  evento_macro: "Medindo a reação a eventos macro",
  calculadora: "Calculando",
};

export function toolLabel(tool: string): string {
  return TOOL_LABELS[tool] ?? tool;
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
  if (tool === "evento_macro") return [args.tipo, args.data, args.ativo].filter(Boolean).join(" · ") || "recentes";
  if (tool === "metricas_cvm") {
    const metrics = Array.isArray(args.metricas) ? args.metricas.join(", ") : "";
    return [args.empresa, metrics, args.periodo].filter(Boolean).join(" · ");
  }
  return [args.consulta, args.empresa, args.periodo].filter(Boolean).join(" · ");
}

export function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-");
  return `${day}/${month}/${year}`;
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function seconds(ms: number): string {
  return `${(ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s`;
}

export const STATUS_LABELS: Record<string, string> = {
  pending: "Na fila",
  downloaded: "Baixado",
  parsed: "Processado",
  embedded: "Pesquisável",
  failed: "Com falha",
  duplicate: "Duplicado",
  superseded: "Versão antiga",
  archived: "Só arquivado",
  queued: "Na fila",
  running: "Rodando",
  succeeded: "Concluído",
};

/** Labels for the counters a collection job reports (backend/app/workers/collect.py). */
export const JOB_RESULT_LABELS: Record<string, string> = {
  companies: "empresas",
  filings_in_scope: "documentos no escopo",
  statement_rows_inserted: "linhas de demonstrações",
  downloads_queued: "downloads",
  parses_queued: "parsings",
  embeds_queued: "embeddings",
};

/** "2026-09-30" -> "3T26": the quarter a period ends, the way Brazilian reports name it. */
export function quarter(iso: string): string {
  const [year, month] = iso.slice(0, 7).split("-");
  return `${Math.ceil(Number(month) / 3)}T${year.slice(2)}`;
}

const relative = new Intl.RelativeTimeFormat("pt-BR", { numeric: "auto" });

/** "há 5 minutos", "ontem", "há 3 dias"; older than a month: the date. */
export function ago(iso: string, now = Date.now()): string {
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 60) return "agora";
  if (abs < 3600) return relative.format(Math.round(seconds / 60), "minute");
  if (abs < 86_400) return relative.format(Math.round(seconds / 3600), "hour");
  if (abs < 30 * 86_400) return relative.format(Math.round(seconds / 86_400), "day");
  return formatDate(iso);
}
