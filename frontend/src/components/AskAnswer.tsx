import type { ReactNode } from "react";
import type { AskResult } from "../api/types";
import { seconds } from "../lib/format";
import { AnswerText } from "./AnswerText";
import { FactCard, PassageCard } from "./Citations";

export function Badges({ found, grounded }: { found: boolean; grounded: boolean }) {
  const base = "rounded-sm px-2 py-0.5 text-xs font-medium";
  if (!found) return <span className={`${base} bg-surface text-muted`}>não encontrado</span>;
  return grounded ? (
    <span className={`${base} bg-accent-soft text-accent`}>com fontes</span>
  ) : (
    <span
      className={`${base} bg-warn-soft text-warn`}
      title="O modelo disse ter encontrado, mas nenhuma fonte citada era válida"
    >
      sem fonte válida
    </span>
  );
}

/** The answer card shared by both modes: badge, timing, text with citation buttons. */
export function AnswerCard({
  found,
  grounded,
  meta,
  answer,
  ids,
  children,
}: {
  found: boolean;
  grounded: boolean;
  meta: string;
  answer: string;
  ids: Set<string>;
  children?: ReactNode;
}) {
  return (
    <div className="card enter p-6">
      <div className="mb-3 flex items-center justify-between gap-3">
        <Badges found={found} grounded={grounded} />
        <span className="num text-xs text-faint">{meta}</span>
      </div>
      <AnswerText text={answer} ids={ids} />
      {children}
    </div>
  );
}

export function SourceSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="enter">
      <h3 className="mb-3 text-xs font-medium tracking-wider text-muted uppercase">{title}</h3>
      <ul className="grid gap-3 sm:grid-cols-2">{children}</ul>
    </div>
  );
}

export function AskAnswer({ result }: { result: AskResult }) {
  const { interpretation: i } = result;
  const ids = new Set([...result.facts, ...result.passages].map((c) => c.id));
  return (
    <section className="space-y-6">
      <AnswerCard
        found={result.found}
        grounded={result.grounded}
        meta={`${seconds(result.elapsed_ms)}${result.model ? ` · ${result.model}` : " · sem chamada ao LLM"}`}
        answer={result.answer}
        ids={ids}
      >
        <p className="mt-4 border-t border-line pt-3 text-xs text-faint">
          Entendi: {i.tickers.length ? i.tickers.join(" e ") : "qualquer empresa"} ·{" "}
          {i.period ?? "qualquer período"}
          {i.metrics.length ? ` · ${i.metrics.map((m) => m.replaceAll("_", " ")).join(", ")}` : ""}
        </p>
      </AnswerCard>

      {result.facts.length > 0 && (
        <SourceSection title="Números da CVM">
          {result.facts.map((f) => (
            <FactCard key={f.id} f={f} />
          ))}
        </SourceSection>
      )}
      {result.passages.length > 0 && (
        <SourceSection title="Trechos citados">
          {result.passages.map((p) => (
            <PassageCard key={p.id} p={p} />
          ))}
        </SourceSection>
      )}
    </section>
  );
}
