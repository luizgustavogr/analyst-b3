import { useState } from "react";

export type Mode = "ask" | "agent";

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
  const valid = question.trim().length >= 3;

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid && !busy) onSubmit(question.trim(), mode);
      }}
    >
      <div role="radiogroup" aria-label="Modo" className="inline-flex rounded-lg bg-slate-100 p-1 text-sm">
        {(
          [
            ["ask", "Perguntar", "Documentos e números da CVM · 1 chamada ao LLM"],
            ["agent", "Agente", "Cotação, múltiplos, contas e comparações · 2 a 4 chamadas"],
          ] as const
        ).map(([value, label, hint]) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={mode === value}
            title={hint}
            onClick={() => setMode(value)}
            className={`rounded-md px-3 py-1.5 ${
              mode === value ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-600"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <label className="sr-only" htmlFor="question">
        Pergunta
      </label>
      <textarea
        id="question"
        rows={3}
        maxLength={500}
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            if (valid && !busy) onSubmit(question.trim(), mode);
          }
        }}
        placeholder="Pergunte sobre Petrobras, Vale, Itaú, WEG ou Ambev…"
        className="w-full rounded-xl border border-slate-300 bg-white p-3 text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none"
      />

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="submit"
          disabled={!valid || busy}
          className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          {busy ? "Pensando…" : "Enviar"}
        </button>
        {EXAMPLES[mode].map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => setQuestion(example)}
            className="rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-600 hover:bg-slate-50"
          >
            {example}
          </button>
        ))}
      </div>
    </form>
  );
}
