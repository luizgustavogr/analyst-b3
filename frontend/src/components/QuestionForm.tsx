import { type ReactNode, useEffect, useRef, useState } from "react";
import type { CompanySummary } from "../api/types";
import { type Command, SLASH_MENU_ID, commandQuery, matchCommands, optionId } from "../lib/commands";
import { type Draft, EMPTY_DRAFT } from "../lib/draft";
import { COMPANIES, type Company, examplesFor } from "../lib/companies";
import { locale, pick } from "../i18n";
import { ask } from "../i18n/ask";
import { formatDate, quarter } from "../lib/format";
import { SlashMenu } from "./SlashMenu";

export type Mode = "ask" | "agent";

const MODE_ORDER = ["ask", "agent"] as const;

/** One tile of the home board: ticker, name and what there is to ask about. */
function CompanyTile({
  company,
  stats,
  active,
  onToggle,
}: {
  company: Company;
  stats: CompanySummary | undefined;
  active: boolean;
  onToggle: () => void;
}) {
  const t = pick(ask).form;
  return (
    <button
      type="button"
      aria-pressed={active}
      aria-label={`${company.name} ${company.ticker}`}
      onClick={onToggle}
      className="tile flex flex-col gap-3 px-4 pt-3 pb-3.5"
    >
      <span className="flex items-baseline justify-between gap-2">
        <span className={`num text-lg font-semibold ${active ? "text-accent" : "text-ink"}`}>
          {company.ticker}
        </span>
        <span className="truncate text-sm text-muted">{company.name}</span>
      </span>
      <span className="grid grid-cols-2 gap-2 border-t border-line pt-2.5">
        <span>
          <span className="label block">{t.docs}</span>
          <span className="num text-sm text-ink">{stats ? stats.documents.toLocaleString(locale()) : "–"}</span>
        </span>
        <span title={stats?.latest_filing ? t.lastFiling(formatDate(stats.latest_filing)) : undefined}>
          <span className="label block">{t.statement}</span>
          <span className="num text-sm text-ink">{stats?.latest_period ? quarter(stats.latest_period) : "–"}</span>
        </span>
      </span>
    </button>
  );
}

export function QuestionForm({
  busy,
  onSubmit,
  companies,
  compact = false,
  draft: outerDraft,
  onDraftChange,
  guide,
}: {
  busy: boolean;
  onSubmit: (question: string, mode: Mode) => void;
  /** Numbers for the company board (GET /companies); tiles show "–" until they arrive. */
  companies?: CompanySummary[];
  /** Once an answer is on screen, the board shrinks to a row of chips. */
  compact?: boolean;
  /** Held by the caller so it outlives this form; without it the form keeps its own. */
  draft?: Draft;
  onDraftChange?: (draft: Draft) => void;
  /** Shown between the title and the company board (the "Como usar" panel). */
  guide?: ReactNode;
}) {
  const texts = pick(ask);
  const t = texts.form;
  const [ownDraft, setOwnDraft] = useState<Draft>(EMPTY_DRAFT);
  const { question, mode, company } = outerDraft ?? ownDraft;
  const update = (change: Partial<Draft>) => {
    const next = { ...(outerDraft ?? ownDraft), ...change };
    if (onDraftChange) onDraftChange(next);
    else setOwnDraft(next);
  };
  const setQuestion = (value: string) => update({ question: value });
  const setMode = (value: Mode) => update({ mode: value });
  const setCompany = (value: Company | null) => update({ company: value });
  const field = useRef<HTMLTextAreaElement>(null);
  const valid = question.trim().length >= 3;
  const submit = () => {
    if (valid && !busy) onSubmit(question.trim(), mode);
  };
  const statsFor = (c: Company) => companies?.find((s) => s.tickers.includes(c.ticker));
  const toggle = (c: Company) => setCompany(company?.ticker === c.ticker ? null : c);

  // The "/" menu: open while the field holds "/word" (see commandQuery), until Esc.
  const latest = companies?.map((s) => s.latest_period).filter((p): p is string => !!p).sort().at(-1);
  const ctx = { draft: outerDraft ?? ownDraft, quarter: latest ? quarter(latest) : quarter("2026-09-30") };
  const examples = company ? examplesFor(mode, company, ctx.quarter) : texts.examples[mode];
  const query = commandQuery(question);
  const [active, setActive] = useState(0);
  const [dismissed, setDismissed] = useState(false);
  const menuOpen = query !== null && !dismissed;
  const matches = menuOpen ? matchCommands(query) : [];
  const run = (command: Command) => {
    update(command.apply(ctx));
    field.current?.focus();
  };

  // "/" anywhere on the page jumps to the question, unless the user is typing.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && e.target.closest("input, textarea, select");
      if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        field.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const choose = (example: string) => {
    setQuestion(example);
    field.current?.focus();
  };

  return (
    <form
      className="space-y-6"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="label flex items-center gap-2">
            <span className="text-accent">●</span> {t.eyebrow}
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink sm:text-[2rem]">
            {t.title}
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            {t.lead}
          </p>
        </div>

        {/* Segmented control: one indicator slides to the chosen mode. */}
        <div
          role="radiogroup"
          aria-label={t.mode}
          className="relative grid grid-cols-2 border border-line bg-panel p-0.5 font-mono text-xs tracking-[0.06em] uppercase"
        >
          <span
            aria-hidden
            className="absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] bg-accent-soft shadow-[inset_0_-2px_0_var(--color-accent)] transition-transform duration-[240ms] ease-[var(--ease-ui)]"
            style={{ transform: mode === "agent" ? "translateX(100%)" : "none" }}
          />
          {MODE_ORDER.map((value) => ({ value, ...texts.modes[value] })).map((m) => (
            <button
              key={m.value}
              type="button"
              role="radio"
              aria-checked={mode === m.value}
              title={m.hint}
              onClick={() => setMode(m.value)}
              className={`relative z-10 px-4 py-2 transition-colors duration-150 ${
                mode === m.value ? "font-semibold text-accent" : "text-muted hover:text-ink"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {guide}

      {/* The board first: pick a company, then ask. */}
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <span className="label">{compact ? t.companies : t.companiesFull}</span>
        </div>
        {compact ? (
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t.byCompany}>
            {COMPANIES.map((c) => {
              const active = company?.ticker === c.ticker;
              return (
                <button
                  key={c.ticker}
                  type="button"
                  aria-pressed={active}
                  aria-label={`${c.name} ${c.ticker}`}
                  onClick={() => toggle(c)}
                  className={`flex items-center gap-1.5 border px-2.5 py-1 text-xs transition-colors duration-150 ${
                    active
                      ? "border-accent bg-accent-soft text-accent"
                      : "border-line bg-panel text-muted hover:border-line-strong hover:text-ink"
                  }`}
                >
                  <span className="num font-semibold">{c.ticker}</span>
                  <span className="opacity-80">{c.name}</span>
                </button>
              );
            })}
          </div>
        ) : (
          <div
            className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5"
            role="group"
            aria-label={t.byCompany}
          >
            {COMPANIES.map((c) => (
              <CompanyTile
                key={c.ticker}
                company={c}
                stats={statsFor(c)}
                active={company?.ticker === c.ticker}
                onToggle={() => toggle(c)}
              />
            ))}
          </div>
        )}
      </div>

      {/* The prompt: a terminal line with the cursor sign in front. */}
      <div className="relative">
      <div className="card transition-colors duration-150 focus-within:border-accent">
        <div className="card-head">
          <span className="label">
            {mode === "ask" ? t.query : t.agent}
            <span className="text-line-strong"> // </span>
            {texts.modes[mode].hint}
          </span>
          <span className="label hidden sm:inline">
            <kbd className="border border-line-strong px-1 text-muted">/</kbd> {t.focus} ·{" "}
            <kbd className="border border-line-strong px-1 text-muted">↵</kbd> {t.send}
          </span>
        </div>
        <div className="flex gap-3 px-4 pt-3.5">
          <span aria-hidden className="num pt-[0.2rem] text-lg leading-snug font-semibold text-accent select-none">
            &gt;
          </span>
          <label className="sr-only" htmlFor="question">
            {t.question}
          </label>
          <textarea
            id="question"
            ref={field}
            rows={2}
            maxLength={500}
            value={question}
            onChange={(e) => {
              setQuestion(e.target.value);
              setActive(0);
              setDismissed(false);
            }}
            onBlur={() => setDismissed(true)}
            aria-autocomplete="list"
            aria-controls={menuOpen && matches.length ? SLASH_MENU_ID : undefined}
            aria-activedescendant={menuOpen && matches[active] ? optionId(matches[active].name) : undefined}
            onKeyDown={(e) => {
              if (menuOpen) {
                const n = matches.length;
                if (e.key === "ArrowDown" && n) {
                  e.preventDefault();
                  setActive((active + 1) % n);
                  return;
                }
                if (e.key === "ArrowUp" && n) {
                  e.preventDefault();
                  setActive((active - 1 + n) % n);
                  return;
                }
                if ((e.key === "Enter" && !e.shiftKey) || e.key === "Tab") {
                  // A half-typed command is never sent as a question.
                  if (n || e.key === "Enter") e.preventDefault();
                  if (n) run(matches[active]);
                  return;
                }
                if (e.key === "Escape") {
                  e.preventDefault();
                  setDismissed(true);
                  return;
                }
              }
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder={t.placeholder}
            className="block w-full resize-none bg-transparent font-mono text-[1rem] leading-relaxed text-ink caret-accent placeholder:text-faint focus:outline-none focus-visible:outline-none"
          />
        </div>
        <div className="flex items-center justify-between gap-3 px-4 pt-1 pb-3">
          <span className="num text-xs text-faint">{question.length}/500</span>
          <button type="submit" disabled={!valid || busy} className="btn btn-primary">
            {busy ? t.thinking : t.submit}
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2.2} aria-hidden>
              <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="square" />
            </svg>
          </button>
        </div>
      </div>
      {menuOpen && (
        <SlashMenu commands={matches} active={active} ctx={ctx} onPick={run} onHover={setActive} />
      )}
      </div>

      <div className="space-y-1.5">
        <span className="label block">{company ? `${t.suggestions} · ${company.name}` : t.suggestions} · {t.clickToUse}</span>
        <div className="flex flex-col items-start gap-0.5">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => choose(example)}
              className="group flex items-baseline gap-2 px-1 py-1 text-left text-sm text-muted transition-colors duration-150 hover:text-ink"
            >
              <span aria-hidden className="num text-faint transition-colors duration-150 group-hover:text-accent">
                ↳
              </span>
              {example}
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}
