import { COMPANIES, type Company } from "./companies";
import type { Draft } from "./draft";

/** What a command needs to know to fill in a question. */
export interface CommandContext {
  draft: Draft;
  quarter: string; // the latest quarter with statements, e.g. "3T26"
}

export type CommandGroup = "Modo" | "Empresa" | "Perguntas prontas";

export interface Command {
  name: string; // typed after the slash
  group: CommandGroup;
  /** One line in the menu; for templates, the question it will write. */
  describe: (ctx: CommandContext) => string;
  /** The draft after the command: the "/..." text is always replaced. */
  apply: (ctx: CommandContext) => Draft;
}

// Templates need a company: the one picked, or Petrobras (shown in the menu before choosing).
const target = (ctx: CommandContext): Company => ctx.draft.company ?? COMPANIES[0];
const of = (c: Company) => `${c.of} ${c.name}`;
const year = (quarter: string) => `20${quarter.slice(-2)}`;

function template(
  name: string,
  mode: Draft["mode"],
  question: (c: Company, ctx: CommandContext) => string,
): Command {
  return {
    name,
    group: "Perguntas prontas",
    describe: (ctx) => question(target(ctx), ctx),
    apply: (ctx) => ({ ...ctx.draft, mode, company: target(ctx), question: question(target(ctx), ctx) }),
  };
}

export const COMMANDS: Command[] = [
  {
    name: "perguntar",
    group: "Modo",
    describe: () => "Modo Perguntar: documentos e números da CVM",
    apply: ({ draft }) => ({ ...draft, mode: "ask", question: "" }),
  },
  {
    name: "agente",
    group: "Modo",
    describe: () => "Modo Agente: cotação, múltiplos, contas e comparações",
    apply: ({ draft }) => ({ ...draft, mode: "agent", question: "" }),
  },
  ...COMPANIES.map(
    (c): Command => ({
      name: c.ticker.toLowerCase(),
      group: "Empresa",
      describe: () => `${c.name}: sugestões e perguntas prontas sobre ela`,
      apply: ({ draft }) => ({ ...draft, company: c, question: "" }),
    }),
  ),
  template("lucro", "ask", (c, { quarter }) => `Qual foi o lucro líquido ${of(c)} no ${quarter}?`),
  template("receita", "ask", (c, { quarter }) =>
    c.ticker === "ITUB4"
      ? `Como evoluiu a carteira de crédito ${of(c)} no ${quarter}?`
      : `Qual foi a receita líquida ${of(c)} no ${quarter}?`,
  ),
  template("fatos", "ask", (c, { quarter }) => `${c.name} divulgou algum fato relevante em ${year(quarter)}?`),
  template("margem", "agent", (c, { quarter }) => `Qual foi a margem líquida ${of(c)} no ${quarter}?`),
  template("pl", "agent", (c) => `Qual o P/L ${of(c)}?`),
  template("dy", "agent", (c) => `Qual o dividend yield ${of(c)}?`),
  template("comparar", "agent", (c) => {
    // Against Vale; Vale itself is compared with Petrobras.
    const other = c.ticker === "VALE3" ? COMPANIES[0] : COMPANIES[1];
    return `O P/L ${of(c)} está acima ou abaixo do ${of(other)}?`;
  }),
];

/**
 * The text after the slash, when the field holds a command being typed: it starts
 * with "/" and has no space yet. Anything else is a question ("P/L" never opens the
 * menu: its slash is not the first character).
 */
export function commandQuery(text: string): string | null {
  return /^\/\S*$/.test(text) ? text.slice(1).toLowerCase() : null;
}

/** Commands for what was typed: names that start with it first, then names that contain it. */
export function matchCommands(query: string): Command[] {
  const starts = COMMANDS.filter((c) => c.name.startsWith(query));
  const contains = COMMANDS.filter((c) => !c.name.startsWith(query) && c.name.includes(query));
  return [...starts, ...contains];
}

/** Ids that tie the question field to the menu (aria-controls, aria-activedescendant). */
export const SLASH_MENU_ID = "comandos";
export const optionId = (name: string) => `comando-${name}`;
