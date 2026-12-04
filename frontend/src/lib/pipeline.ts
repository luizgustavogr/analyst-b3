import type { PanelStatus, StatusCount } from "../api/types";

/**
 * The eight pipeline statuses folded into the four groups the panel charts: what is
 * searchable, what is still moving, what stays put on purpose, and what failed.
 */
export type StageGroup = "searchable" | "progress" | "parked" | "failed";

export const GROUPS: { key: StageGroup; label: string; hint: string }[] = [
  { key: "searchable", label: "Pesquisável", hint: "entra nas buscas das respostas" },
  { key: "progress", label: "Em andamento", hint: "na fila, baixado ou processado" },
  { key: "parked", label: "Parado de propósito", hint: "versão antiga, só arquivado ou duplicado" },
  { key: "failed", label: "Com falha", hint: "parou com erro" },
];

const GROUP_OF: Record<PanelStatus, StageGroup> = {
  embedded: "searchable",
  pending: "progress",
  downloaded: "progress",
  parsed: "progress",
  superseded: "parked",
  archived: "parked",
  duplicate: "parked",
  failed: "failed",
};

export type TypeSplit = { docType: string; total: number } & Record<StageGroup, number>;

const empty = () => ({ searchable: 0, progress: 0, parked: 0, failed: 0 });

/** One row per document type, largest first, plus the totals for the KPI tiles. */
export function splitByType(rows: StatusCount[]): { types: TypeSplit[]; totals: Record<StageGroup, number> & { total: number } } {
  const byType = new Map<string, TypeSplit>();
  const totals = { ...empty(), total: 0 };
  for (const r of rows) {
    const t = byType.get(r.doc_type) ?? { docType: r.doc_type, total: 0, ...empty() };
    const g = GROUP_OF[r.status] ?? "progress";
    t[g] += r.count;
    t.total += r.count;
    totals[g] += r.count;
    totals.total += r.count;
    byType.set(r.doc_type, t);
  }
  return { types: [...byType.values()].sort((a, b) => b.total - a.total), totals };
}
