import type { MarketNetwork, NetworkNode } from "../api/types";
import { COMPANIES } from "./companies";

/** Names for the codes that are not tickers, and the covered companies' names. */
const NAMES: Record<string, string> = {
  BOVA11: "Ibovespa",
  BRENT: "Brent",
  USDBRL: "Dólar",
  IRONORE: "Minério de ferro",
  ...Object.fromEntries(COMPANIES.map((c) => [c.ticker, c.name])),
};

/** The always-shown comparisons: the market, oil, the dollar and iron ore. */
export const REFERENCES = ["BOVA11", "BRENT", "USDBRL", "IRONORE"] as const;

/** Only the three largest communities get a hue (more can't be told apart, see index.css). */
export const COLORED_COMMUNITIES = 3;

const SHORT: Record<string, string> = { BOVA11: "IBOV", USDBRL: "DÓLAR", IRONORE: "MINÉRIO" };

export function nodeLabel(code: string): string {
  return SHORT[code] ?? code;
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

/** The walk from `from` to `to` along the tree (unique in a tree), or null if they are not linked. */
export function treePath(net: MarketNetwork, from: string, to: string): string[] | null {
  if (from === to) return null;
  const links = new Map<string, string[]>();
  for (const e of net.edges) {
    links.set(e.a, [...(links.get(e.a) ?? []), e.b]);
    links.set(e.b, [...(links.get(e.b) ?? []), e.a]);
  }
  const previous = new Map<string, string>([[from, from]]);
  const queue = [from];
  while (queue.length) {
    const code = queue.shift()!;
    if (code === to) break;
    for (const next of links.get(code) ?? []) {
      if (!previous.has(next)) {
        previous.set(next, code);
        queue.push(next);
      }
    }
  }
  if (!previous.has(to)) return null;
  const walk = [to];
  while (walk[0] !== from) walk.unshift(previous.get(walk[0])!);
  return walk;
}

export function edgeRho(net: MarketNetwork, a: string, b: string): number | null {
  const e = net.edges.find((x) => (x.a === a && x.b === b) || (x.a === b && x.b === a));
  return e ? e.rho : null;
}
