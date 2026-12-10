import type { ReactNode } from "react";
import type { AskResult } from "../api/types";
import { pick } from "../i18n";
import { answer as texts } from "../i18n/answer";
import { metricLabel, seconds } from "../lib/format";
import { AnswerText } from "./AnswerText";
import { FactCard, PassageCard } from "./Citations";

export function Badges({ found, grounded }: { found: boolean; grounded: boolean }) {
  const t = pick(texts).badges;
  const base = "label inline-flex items-center gap-1.5 border px-2 py-0.5";
  if (!found) return <span className={`${base} border-line text-muted`}>{t.notFound}</span>;
  return grounded ? (
    <span className={`${base} border-pos/40 bg-pos-soft text-pos`}>
      <span className="dot" aria-hidden />
      {t.withSources}
    </span>
  ) : (
    <span
      className={`${base} border-warn/40 bg-warn-soft text-warn`}
      title={t.noValidSourceHint}
    >
      {t.noValidSource}
    </span>
  );
}

/** The headline number of an answer, read out large: its first cited fact. */
export interface Readout {
  id?: string;
  label: string;
  value: string;
  period: string;
  derived?: boolean;
}

function HeroReadout({ r }: { r: Readout }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-line pb-5">
      <div className="min-w-0">
        <div className="label">{r.label}</div>
        <div className="num mt-1.5 text-[2.25rem] leading-none font-semibold tracking-tight text-accent sm:text-[2.75rem]">
          {r.value}
        </div>
      </div>
      <div className="label flex items-center gap-2">
        <span className="border border-line-strong px-1.5 py-0.5 text-ink">{r.period}</span>
        {r.derived && <span className="text-warn">{pick(texts).calc}</span>}
        {r.id && <span className="text-accent">[{r.id}]</span>}
      </div>
    </div>
  );
}

/** The answer card shared by both modes: badge, timing, text with citation buttons. */
export function AnswerCard({
  found,
  grounded,
  meta,
  answer,
  ids,
  hero,
  children,
}: {
  found: boolean;
  grounded: boolean;
  meta: string;
  answer: string;
  ids: Set<string>;
  hero?: Readout | null;
  children?: ReactNode;
}) {
  return (
    <div className="card enter overflow-hidden border-t-2 border-t-accent">
      <div className="card-head">
        <span className="flex items-center gap-3">
          <span className="label text-ink">{pick(texts).answer}</span>
          <Badges found={found} grounded={grounded} />
        </span>
        <span className="num text-xs text-faint">{meta}</span>
      </div>
      <div className="p-6">
        {hero && <HeroReadout r={hero} />}
        <AnswerText text={answer} ids={ids} />
        {children}
      </div>
    </div>
  );
}

export function SourceSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="enter">
      <h3 className="label mb-3 flex items-center gap-3 after:h-px after:flex-1 after:bg-line">{title}</h3>
      <ul className="grid gap-3 sm:grid-cols-2">{children}</ul>
    </div>
  );
}

export function AskAnswer({ result }: { result: AskResult }) {
  const t = pick(texts);
  const { interpretation: i } = result;
  const ids = new Set([...result.facts, ...result.passages].map((c) => c.id));
  return (
    <section className="space-y-6">
      <AnswerCard
        found={result.found}
        grounded={result.grounded}
        meta={`${seconds(result.elapsed_ms)}${result.model ? ` · ${result.model}` : ` · ${t.noLlmCall}`}`}
        answer={result.answer}
        ids={ids}
        hero={readout(result)}
      >
        <p className="num mt-5 border-t border-line pt-3 text-xs text-faint">
          <span className="text-accent">&gt;</span> {t.understood}: {i.tickers.length ? i.tickers.join(t.and) : t.anyCompany} ·{" "}
          {i.period ?? t.anyPeriod}
          {i.metrics.length ? ` · ${i.metrics.map(metricLabel).join(", ")}` : ""}
        </p>
      </AnswerCard>

      {result.facts.length > 0 && (
        <SourceSection title={t.cvmFigures}>
          {result.facts.map((f) => (
            <FactCard key={f.id} f={f} />
          ))}
        </SourceSection>
      )}
      {result.passages.length > 0 && (
        <SourceSection title={t.citedPassages}>
          {result.passages.map((p) => (
            <PassageCard key={p.id} p={p} />
          ))}
        </SourceSection>
      )}
    </section>
  );
}

function readout(result: AskResult): Readout | null {
  const f = result.found ? result.facts[0] : undefined;
  if (!f) return null;
  const who = result.interpretation.tickers.join(" · ");
  const what = metricLabel(f.metric);
  return { id: f.id, label: who ? `${who} · ${what}` : what, value: f.value, period: f.period, derived: f.derived };
}
