import { pdfUrl } from "../api/client";
import type { AgentCitation, FactCitation, PassageCitation } from "../api/types";
import { formatDate } from "../lib/format";

const card = "rounded-lg border border-slate-200 bg-white p-3 text-sm";

export function PassageCard({ p }: { p: Omit<PassageCitation, "id"> & { id?: string } }) {
  return (
    <li className={card}>
      <div className="font-medium text-slate-800">
        {p.ticker} · {p.doc_type}
        {p.title && p.title !== p.doc_type ? ` · ${p.title}` : ""}
      </div>
      <div className="mt-1 text-slate-500">
        {formatDate(p.reference_date)} · página {p.pages}
      </div>
      <div className="mt-2 flex gap-3">
        <a
          className="font-medium text-blue-700 hover:underline"
          href={pdfUrl(p.document_id, p.pages)}
          target="_blank"
          rel="noreferrer"
        >
          Abrir na p. {p.pages.split("-")[0]}
        </a>
        <a
          className="text-slate-500 hover:underline"
          href={p.source_url}
          target="_blank"
          rel="noreferrer"
        >
          Original na CVM
        </a>
      </div>
    </li>
  );
}

export function FactCard({ f }: { f: Omit<FactCitation, "id"> & { ticker?: string } }) {
  return (
    <li className={card}>
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-mono text-slate-600">
          {f.ticker ? `${f.ticker} · ` : ""}
          {f.metric}
        </span>
        <span className="text-base font-semibold text-slate-900">{f.value}</span>
      </div>
      <div className="mt-1 text-slate-500">
        {f.period}
        {f.derived && (
          <span
            className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-800"
            title="A CVM não publica o 4º trimestre: é o ano (DFP) menos 9 meses (ITR)"
          >
            calculado
          </span>
        )}
      </div>
      <div className="mt-1 text-xs text-slate-400">{f.source}</div>
    </li>
  );
}

function MarketCard({ data }: { data: Record<string, unknown> }) {
  const values = (data.data ?? {}) as Record<string, unknown>;
  const shown = Object.entries(values).filter(
    ([, v]) => typeof v === "number" || typeof v === "string",
  );
  return (
    <li className={card}>
      <div className="font-medium text-slate-800">
        {String(data.ticker)} · {String(data.kind)}{" "}
        <span className="font-normal text-slate-500">
          (fim de dia, consultado em {formatDate(String(data.fetched_on))})
        </span>
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-slate-600">
        {shown.slice(0, 8).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="font-mono text-xs">{k}</dt>
            <dd className="text-right">{String(v)}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-2 text-xs text-slate-400">{String(data.source)}</div>
    </li>
  );
}

function CalculationCard({ data }: { data: Record<string, unknown> }) {
  return (
    <li className={card}>
      <span className="font-mono text-slate-700">{String(data.expression)}</span>
      <span className="ml-2 font-semibold text-slate-900">
        = {Number(data.result).toLocaleString("pt-BR", { maximumFractionDigits: 4 })}
      </span>
    </li>
  );
}

export function AgentCitations({ citations }: { citations: AgentCitation[] }) {
  if (!citations.length) return null;
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {citations.map((c) => {
        switch (c.kind) {
          case "passage":
            return <PassageCard key={c.id} p={c.data as unknown as PassageCitation} />;
          case "fact":
            return <FactCard key={c.id} f={c.data as unknown as FactCitation} />;
          case "market":
            return <MarketCard key={c.id} data={c.data} />;
          case "calculation":
            return <CalculationCard key={c.id} data={c.data} />;
        }
      })}
    </ul>
  );
}
