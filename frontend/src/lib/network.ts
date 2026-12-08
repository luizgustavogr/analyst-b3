import type { MarketNetwork, NetworkNode } from "../api/types";
import { COMPANIES } from "./companies";

/** Names for the codes that are not tickers, and the covered companies' names. */
const NAMES: Record<string, string> = {
  BOVA11: "Ibovespa",
  BRENT: "Brent",
  USDBRL: "Dólar",
  ...Object.fromEntries(COMPANIES.map((c) => [c.ticker, c.name])),
};

/** The always-shown comparisons: the market, oil and the dollar. */
export const REFERENCES = ["BOVA11", "BRENT", "USDBRL"] as const;

/** Only the three largest communities get a hue (more can't be told apart, see index.css). */
export const COLORED_COMMUNITIES = 3;

export function nodeLabel(code: string): string {
  return code === "BOVA11" ? "IBOV" : code === "USDBRL" ? "DÓLAR" : code;
}

export function nodeName(code: string): string | undefined {
  return NAMES[code];
}

export function communityColor(community: number): string {
  if (community >= 1 && community <= COLORED_COMMUNITIES) return `var(--cat-${community})`;
  return community === 0 ? "transparent" : "var(--faint)";
}

/** +0,46 (signed, Portuguese decimals). */
export function rhoText(rho: number | null | undefined): string {
  if (rho === null || rho === undefined) return "—";
  const s = Math.abs(rho).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${rho < 0 ? "−" : "+"}${s}`;
}

export function rhoOf(net: MarketNetwork, a: string, b: string): number | null {
  const i = net.codes.indexOf(a);
  const j = net.codes.indexOf(b);
  return i < 0 || j < 0 ? null : net.rho[i][j];
}

/** Every other asset by correlation with `code`, strongest first. */
export function ranked(net: MarketNetwork, code: string): { code: string; rho: number }[] {
  const i = net.codes.indexOf(code);
  if (i < 0) return [];
  return net.codes
    .map((c, j) => ({ code: c, rho: net.rho[i][j] }))
    .filter((r): r is { code: string; rho: number } => r.code !== code && r.rho !== null)
    .sort((x, y) => y.rho - x.rho);
}

export function treeLinks(net: MarketNetwork, code: string): string[] {
  return net.edges.filter((e) => e.a === code || e.b === code).map((e) => (e.a === code ? e.b : e.a));
}

/** Communities with their members, largest first; 0 (alone) last. */
export function communities(net: MarketNetwork): { id: number; members: NetworkNode[] }[] {
  const groups = new Map<number, NetworkNode[]>();
  for (const n of net.nodes) groups.set(n.community, [...(groups.get(n.community) ?? []), n]);
  return [...groups.entries()]
    .map(([id, members]) => ({ id, members }))
    .sort((a, b) => (a.id === 0 ? 1 : b.id === 0 ? -1 : a.id - b.id));
}

export function networkLink(code: string): string {
  return `/rede?ativo=${encodeURIComponent(code)}`;
}
