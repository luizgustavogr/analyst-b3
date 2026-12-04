import type { AskResult } from "../api/types";
import { seconds } from "../lib/format";
import { FactCard, PassageCard } from "./Citations";

export function Badges({ found, grounded }: { found: boolean; grounded: boolean }) {
  if (!found) {
    return <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">não encontrado</span>;
  }
  return grounded ? (
    <span className="rounded bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800">com fontes</span>
  ) : (
    <span
      className="rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800"
      title="O modelo disse ter encontrado, mas nenhuma fonte citada era válida"
    >
      sem fonte válida
    </span>
  );
}

export function AskAnswer({ result }: { result: AskResult }) {
  const { interpretation: i } = result;
  return (
    <section className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-2 flex items-center justify-between gap-3">
          <Badges found={result.found} grounded={result.grounded} />
          <span className="text-xs text-slate-400">
            {seconds(result.elapsed_ms)}
            {result.model ? ` · ${result.model}` : " · sem chamada ao LLM"}
          </span>
        </div>
        <p className="whitespace-pre-line text-slate-800">{result.answer}</p>
        <p className="mt-3 text-xs text-slate-400">
          Entendi: {i.tickers.length ? i.tickers.join(" e ") : "qualquer empresa"} ·{" "}
          {i.period ?? "qualquer período"}
          {i.metrics.length ? ` · ${i.metrics.join(", ")}` : ""}
        </p>
      </div>

      {result.facts.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-slate-700">Números da CVM</h3>
          <ul className="grid gap-2 sm:grid-cols-2">
            {result.facts.map((f) => (
              <FactCard key={f.id} f={f} />
            ))}
          </ul>
        </div>
      )}
      {result.passages.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-slate-700">Trechos citados</h3>
          <ul className="grid gap-2 sm:grid-cols-2">
            {result.passages.map((p) => (
              <PassageCard key={p.id} p={p} />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
