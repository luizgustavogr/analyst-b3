import type { MacroEvent, MacroEventKind } from "../api/types";

export const KIND_LABELS: Record<MacroEventKind, string> = {
  copom: "Copom",
  oil: "Petróleo",
  dollar: "Dólar",
  ore: "Minério",
  news: "Notícias",
};

export function eventLink(id: string, asset?: string): string {
  const params = new URLSearchParams({ evento: id });
  if (asset) params.set("ativo", asset);
  return `/rede?${params}`;
}

/** Shares, index and macro reactions in one map, for the graph. */
export function reactionsOf(event: MacroEvent) {
  return Object.fromEntries(event.reactions.map((r) => [r.code, r]));
}

export const FLAG_TEXT = {
  corporate_action: "movimento acima de 20% num dia (provável grupamento ou desdobramento)",
  partial_window: "janela ainda não terminou",
} as const;
