import type { MacroEvent, MacroEventKind } from "../api/types";
import { getLang, pick } from "../i18n";
import { common } from "../i18n/common";

export function kindLabels(): Record<MacroEventKind, string> {
  return pick(common).kinds;
}

export function eventLink(id: string, asset?: string): string {
  const params = new URLSearchParams({ evento: id });
  if (asset) params.set("ativo", asset);
  return `/rede?${params}`;
}

/** Shares, index and macro reactions in one map, for the graph. */
export function reactionsOf(event: MacroEvent) {
  return Object.fromEntries(event.reactions.map((r) => [r.code, r]));
}

export function eventFlagText(): Record<"corporate_action" | "partial_window", string> {
  return pick(common).eventFlags;
}

type Titled = { id: string; kind: MacroEventKind; title: string; size: number | null };

const SHOCK_NAMES: Partial<Record<MacroEventKind, string>> = {
  oil: "Brent crude",
  dollar: "Dollar (PTAX)",
  ore: "Iron ore (Dalian)",
};

/**
 * The event's title in the interface language. The API writes it in Portuguese; in
 * English it is rebuilt from the event's fields (the Copom statement's own title stays
 * out: it is Portuguese prose). Anything unexpected keeps the original.
 */
export function eventTitle(e: Titled): string {
  if (getLang() === "pt") return e.title;
  const signedPct = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)}%`;
  if (e.kind === "copom") {
    const number = e.id.split("-")[1];
    return number ? `Copom meeting #${number}` : e.title;
  }
  if (e.kind === "news" && e.size !== null) {
    const stories = /(\d+) matérias/.exec(e.title)?.[1];
    const sigmas = `${e.size.toFixed(1)} standard deviations above normal`;
    return stories ? `Spike in news about Brazil: ${stories} stories (${sigmas})` : `Spike in news about Brazil (${sigmas})`;
  }
  const name = SHOCK_NAMES[e.kind];
  return name && e.size !== null ? `${name} ${signedPct(e.size)} on the day` : e.title;
}
