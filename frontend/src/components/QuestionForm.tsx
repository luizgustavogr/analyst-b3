import { useEffect, useRef, useState } from "react";
import { COMPANIES, type Company, examplesFor } from "../lib/companies";

export type Mode = "ask" | "agent";

const MODES = [
  { value: "ask", label: "Perguntar", hint: "Documentos e números da CVM · 1 chamada ao LLM" },
  { value: "agent", label: "Agente", hint: "Cotação, múltiplos, contas e comparações · 2 a 4 chamadas" },
] as const;

const EXAMPLES: Record<Mode, string[]> = {
  ask: [
    "Qual foi o lucro líquido da Petrobras no 4T25?",
    "Como evoluiu a carteira de crédito do Itaú no 2T26?",
    "A Vale anunciou recompra de ações em 2026?",
  ],
  agent: [
    "Qual o P/L da Petrobras?",
    "Qual foi a margem líquida da WEG no 3T26?",
    "O P/L da Petrobras está acima ou abaixo do da Vale?",
  ],
};

export function QuestionForm({
  busy,
  onSubmit,
}: {
  busy: boolean;
  onSubmit: (question: string, mode: Mode) => void;
}) {
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<Mode>("ask");
  const [company, setCompany] = useState<Company | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const valid = question.trim().length >= 3;
  const submit = () => {
    if (valid && !busy) onSubmit(question.trim(), mode);
  };
  const examples = company ? examplesFor(mode, company) : EXAMPLES[mode];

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

  const pick = (example: string) => {
    setQuestion(example);
    field.current?.focus();
  };

  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-[1.75rem]">
            Pergunte sobre Petrobras, Vale, Itaú, WEG e Ambev
          </h1>
          <p className="mt-1 text-sm text-muted">
            Respostas com a fonte de cada número: documentos e demonstrações enviados à CVM.
          </p>
        </div>

        {/* Segmented control: one indicator slides to the chosen mode. */}
        <div role="radiogroup" aria-label="Modo" className="relative grid grid-cols-2 rounded-md bg-surface p-1 text-sm">
          <span
            aria-hidden
            className="absolute inset-y-1 left-1 w-[calc(50%-4px)] rounded-sm bg-panel shadow-[0_1px_2px_var(--shadow)] transition-transform duration-[240ms] ease-[var(--ease-ui)]"
            style={{ transform: mode === "agent" ? "translateX(100%)" : "none" }}
          />
          {MODES.map((m) => (
            <button
              key={m.value}
              type="button"
              role="radio"
              aria-checked={mode === m.value}
              title={m.hint}
              onClick={() => setMode(m.value)}
              className={`relative z-10 px-4 py-1.5 transition-colors duration-150 ${
                mode === m.value ? "font-medium text-ink" : "text-muted hover:text-ink"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <div className="card focus-within:border-accent transition-colors duration-150">
        <label className="sr-only" htmlFor="question">
          Pergunta
        </label>
        <textarea
          id="question"
          ref={field}
          rows={3}
          maxLength={500}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder="Ex.: qual foi a receita da Ambev no 3T26?"
          className="block w-full resize-none bg-transparent px-4 pt-4 text-[1.0625rem] text-ink placeholder:text-faint focus:outline-none focus-visible:outline-none"
        />
        <div className="flex items-center justify-between gap-3 px-4 pt-1 pb-3">
          <span className="text-xs text-faint">
            {MODES.find((m) => m.value === mode)?.hint}
            <span className="hidden sm:inline">
              {" "}· <kbd className="num rounded-sm border border-line px-1">/</kbd> para perguntar
            </span>
          </span>
          <button type="submit" disabled={!valid || busy} className="btn btn-primary">
            {busy ? "Pensando…" : "Enviar"}
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
              <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Sugestões por empresa">
          <span className="mr-1 text-xs text-faint">Sugestões para</span>
          {COMPANIES.map((c) => {
            const active = company?.ticker === c.ticker;
            return (
              <button
                key={c.ticker}
                type="button"
                aria-pressed={active}
                onClick={() => setCompany(active ? null : c)}
                className={`flex items-center gap-1.5 rounded-sm border px-2.5 py-1 text-xs transition-colors duration-150 ${
                  active
                    ? "border-accent bg-accent-soft text-accent"
                    : "border-line bg-panel text-muted hover:border-line-strong hover:text-ink"
                }`}
              >
                <span className="font-medium">{c.name}</span>{" "}
                <span className="num text-[0.68rem] opacity-70">{c.ticker}</span>
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap gap-2">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => pick(example)}
              className="rounded-sm px-2 py-1 text-left text-sm text-muted transition-colors duration-150 hover:bg-surface hover:text-ink"
            >
              <span aria-hidden className="mr-1.5 text-faint">↳</span>
              {example}
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}
