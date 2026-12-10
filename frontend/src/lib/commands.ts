import { pick } from "../i18n";
import { ask } from "../i18n/ask";
import { COMPANIES, type Company } from "./companies";
import type { Draft } from "./draft";

/** What a command needs to know to fill in a question. */
export interface CommandContext {
  draft: Draft;
  quarter: string; // the latest quarter with statements, e.g. "3T26" or "3Q26"
}

export type CommandGroup = "mode" | "company" | "templates";

export interface Command {
  name: string; // typed after the slash, in the interface language
  group: CommandGroup;
  /** One line in the menu; for templates, the question it will write. */
  describe: (ctx: CommandContext) => string;
  /** The draft after the command: the "/..." text is always replaced. */
  apply: (ctx: CommandContext) => Draft;
}

// Templates need a company: the one picked, or Petrobras (shown in the menu before choosing).
const target = (ctx: CommandContext): Company => ctx.draft.company ?? COMPANIES[0];

function template(
  name: string,
  mode: Draft["mode"],
  question: (c: Company, ctx: CommandContext) => string,
): Command {
  return {
    name,
    group: "templates",
    describe: (ctx) => question(target(ctx), ctx),
    apply: (ctx) => ({ ...ctx.draft, mode, company: target(ctx), question: question(target(ctx), ctx) }),
  };
}

/** The commands in the interface language (names too: /lucro in Portuguese, /profit in English). */
export function commands(): Command[] {
  const t = pick(ask).commands;
  return [
    {
      name: t.ask.name,
      group: "mode",
      describe: () => t.ask.describe,
      apply: ({ draft }) => ({ ...draft, mode: "ask", question: "" }),
    },
    {
      name: t.agent.name,
      group: "mode",
      describe: () => t.agent.describe,
      apply: ({ draft }) => ({ ...draft, mode: "agent", question: "" }),
    },
    ...COMPANIES.map(
      (c): Command => ({
        name: c.ticker.toLowerCase(),
        group: "company",
        describe: () => t.company(c.name),
        apply: ({ draft }) => ({ ...draft, company: c, question: "" }),
      }),
    ),
    template(t.profit.name, "ask", (c, { quarter }) => t.profit.question(c, quarter)),
    template(t.revenue.name, "ask", (c, { quarter }) => t.revenue.question(c, quarter)),
    template(t.facts.name, "ask", (c, { quarter }) => t.facts.question(c, quarter)),
    template(t.margin.name, "agent", (c, { quarter }) => t.margin.question(c, quarter)),
    template(t.pe.name, "agent", (c) => t.pe.question(c)),
    template(t.dy.name, "agent", (c) => t.dy.question(c)),
    // Against Vale; Vale itself is compared with Petrobras.
    template(t.compare.name, "agent", (c) =>
      t.compare.question(c, c.ticker === "VALE3" ? COMPANIES[0] : COMPANIES[1]),
    ),
  ];
}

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
  const all = commands();
  const starts = all.filter((c) => c.name.startsWith(query));
  const contains = all.filter((c) => !c.name.startsWith(query) && c.name.includes(query));
  return [...starts, ...contains];
}

/** Ids that tie the question field to the menu (aria-controls, aria-activedescendant). */
export const SLASH_MENU_ID = "comandos";
export const optionId = (name: string) => `comando-${name}`;
