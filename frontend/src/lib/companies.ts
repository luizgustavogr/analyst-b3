import type { Mode } from "../components/QuestionForm";
import { pick } from "../i18n";
import { ask } from "../i18n/ask";

/** The five companies in scope, with the article Portuguese uses before each name. */
export const COMPANIES = [
  { ticker: "PETR4", name: "Petrobras", of: "da" },
  { ticker: "VALE3", name: "Vale", of: "da" },
  { ticker: "ITUB4", name: "Itaú", of: "do" },
  { ticker: "WEGE3", name: "WEG", of: "da" },
  { ticker: "ABEV3", name: "Ambev", of: "da" },
] as const;

export type Company = (typeof COMPANIES)[number];

/** "3T26" -> "2T26", "1Q26" -> "4Q25": the quarter before, in the same notation. */
export function previousQuarter(label: string): string {
  const n = Number(label[0]);
  const letter = label[1];
  const year = Number(label.slice(-2));
  return n > 1 ? `${n - 1}${letter}${label.slice(-2)}` : `4${letter}${String(year - 1).padStart(2, "0")}`;
}

/** Ready questions about one company, the kind each mode answers best. */
export function examplesFor(mode: Mode, c: Company, quarter: string): string[] {
  return pick(ask).examplesFor(mode, c, quarter, previousQuarter(quarter));
}
