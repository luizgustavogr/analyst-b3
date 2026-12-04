import type { AgentEvent, AgentResult } from "../api/types";
import { describeArgs, seconds, toolLabel } from "../lib/format";
import { Badges } from "./AskAnswer";
import { AgentCitations } from "./Citations";

type Step = Extract<AgentEvent, { type: "step" | "tool_result" | "answering" }>;

/** The agent's steps as they arrive, then its answer with typed citations. */
export function AgentRun({ steps, result }: { steps: Step[]; result: AgentResult | null }) {
  return (
    <section className="space-y-4">
      <ol className="space-y-1 text-sm" aria-label="Passos do agente">
        {steps.map((s, i) => (
          <li key={i} className="flex gap-2 text-slate-600">
            {s.type === "step" && (
              <>
                <span>→</span>
                <span>
                  <span className="font-medium text-slate-800">{toolLabel(s.tool)}</span>{" "}
                  <span className="font-mono text-xs text-slate-500">{describeArgs(s.tool, s.args)}</span>
                </span>
              </>
            )}
            {s.type === "tool_result" && (
              <>
                <span className="text-emerald-600">✓</span>
                <span className="truncate text-xs text-slate-400">{s.summary}</span>
              </>
            )}
            {s.type === "answering" && (
              <>
                <span>✎</span>
                <span className="font-medium text-slate-800">Escrevendo a resposta</span>
              </>
            )}
          </li>
        ))}
        {!result && (
          <li className="animate-pulse text-slate-400" aria-live="polite">
            trabalhando…
          </li>
        )}
      </ol>

      {result && (
        <>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-2 flex items-center justify-between gap-3">
              <Badges found={result.found} grounded={result.grounded} />
              <span className="text-xs text-slate-400">
                {seconds(result.elapsed_ms)} · {result.llm_calls} chamadas ao LLM
              </span>
            </div>
            <p className="whitespace-pre-line text-slate-800">{result.answer}</p>
            {result.disclaimers.map((d) => (
              <p key={d} className="mt-3 text-xs text-slate-400">
                {d}
              </p>
            ))}
          </div>
          {result.citations.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">Fontes</h3>
              <AgentCitations citations={result.citations} />
            </div>
          )}
        </>
      )}
    </section>
  );
}
