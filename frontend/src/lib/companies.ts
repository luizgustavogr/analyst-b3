import type { Mode } from "../components/QuestionForm";

/** The five companies in scope, with the article Portuguese uses before each name. */
export const COMPANIES = [
  { ticker: "PETR4", name: "Petrobras", of: "da" },
  { ticker: "VALE3", name: "Vale", of: "da" },
  { ticker: "ITUB4", name: "Itaú", of: "do" },
  { ticker: "WEGE3", name: "WEG", of: "da" },
  { ticker: "ABEV3", name: "Ambev", of: "da" },
] as const;

export type Company = (typeof COMPANIES)[number];

/** Ready questions about one company, the kind each mode answers best. */
export function examplesFor(mode: Mode, c: Company): string[] {
  const of = `${c.of} ${c.name}`;
  const bank = c.ticker === "ITUB4";
  return mode === "ask"
    ? [
        `Qual foi o lucro líquido ${of} no 3T26?`,
        bank ? `Como evoluiu a carteira de crédito ${of} no 3T26?` : `Qual foi a receita líquida ${of} no 3T26?`,
        `${c.name} divulgou algum fato relevante em 2026?`,
      ]
    : [
        `Qual o P/L ${of}?`,
        bank ? `Qual o dividend yield ${of}?` : `Qual foi a margem líquida ${of} no 3T26?`,
        `Quanto o lucro ${of} variou do 2T26 para o 3T26?`,
      ];
}
