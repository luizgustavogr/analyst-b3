import type { ReactNode } from "react";
import { pdfUrl } from "../api/client";
import type { AgentCitation, FactCitation, PassageCitation } from "../api/types";
import { locale, pick } from "../i18n";
import { answer } from "../i18n/answer";
import { docTypeLabel, formatDate, metricLabel } from "../lib/format";
import { flagLabels, impactLink, pct, signed } from "../lib/impact";
import { eventLink, eventTitle, kindLabels } from "../lib/events";
import { networkLink, nodeLabel, rhoText } from "../lib/network";
import type { MacroEventKind } from "../api/types";
import type { ImpactFlag } from "../api/types";
import { Link } from "react-router";
import { ImpactBadge } from "./ImpactBadge";
import { cvmUrl } from "../lib/urls";

/** Every source card: an anchor the answer's citation buttons jump to. */
function SourceCard({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <li
      id={id ? `cite-${id}` : undefined}
      tabIndex={id ? -1 : undefined}
      className="card relative border-l-2 border-l-line-strong p-4 text-sm outline-none"
    >
      {id && (
        <span className="num absolute top-3 right-3 border border-accent/40 bg-accent-soft px-1.5 text-[0.7rem] font-semibold text-accent">
          {id}
        </span>
      )}
      {children}
    </li>
  );
}

export function PassageCard({ p }: { p: Omit<PassageCitation, "id"> & { id?: string } }) {
  const t = pick(answer).cards;
  const original = cvmUrl(p.source_url); // null: not a CVM link, so no link at all
  return (
    <SourceCard id={p.id}>
      <div className="pr-10 font-medium text-ink">
        {p.ticker} · {docTypeLabel(p.doc_type)}
      </div>
      {p.title && p.title !== p.doc_type && <div className="mt-0.5 pr-10 text-muted">{p.title}</div>}
      <div className="mt-1 text-faint">
        <span className="num">{formatDate(p.reference_date)}</span> · {t.page}{" "}
        <span className="num">{p.pages}</span>
      </div>
      <div className="mt-3 flex gap-4">
        <a
          className="link font-medium text-accent"
          href={pdfUrl(p.document_id, p.pages)}
          target="_blank"
          rel="noreferrer"
        >
          {t.openAt(p.pages.split("-")[0])}
        </a>
        {original && (
          <a className="link text-muted" href={original} target="_blank" rel="noreferrer">
            {t.original}
          </a>
        )}
      </div>
      <ImpactBadge ticker={p.ticker} documentId={p.document_id} docType={p.doc_type} />
    </SourceCard>
  );
}

export function FactCard({
  f,
}: {
  f: Omit<FactCitation, "id"> & { id?: string; ticker?: string };
}) {
  const t = pick(answer).cards;
  return (
    <SourceCard id={f.id}>
      <div className="pr-10 text-muted">
        {f.ticker ? `${f.ticker} · ` : ""}
        {metricLabel(f.metric)}
      </div>
      <div className="num mt-1 text-2xl font-semibold tracking-tight text-ink">{f.value}</div>
      <div className="mt-1 flex flex-wrap items-center gap-2 text-faint">
        <span>{f.period}</span>
        {f.derived && (
          <span
            className="rounded-sm bg-warn-soft px-1.5 py-0.5 text-xs text-warn"
            title={t.calculatedHint}
          >
            {t.calculated}
          </span>
        )}
      </div>
      <div className="mt-2 text-xs text-faint">{f.source}</div>
    </SourceCard>
  );
}

function MarketCard({ id, data }: { id: string; data: Record<string, unknown> }) {
  const t = pick(answer).cards;
  const values = (data.data ?? {}) as Record<string, unknown>;
  const shown = Object.entries(values).filter(
    ([, v]) => typeof v === "number" || typeof v === "string",
  );
  return (
    <SourceCard id={id}>
      <div className="pr-10 font-medium text-ink">
        {String(data.ticker)} · {String(data.kind)}
      </div>
      <div className="mt-0.5 text-faint">
        {t.endOfDay} <span className="num">{formatDate(String(data.fetched_on))}</span>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1">
        {shown.slice(0, 8).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k.replaceAll("_", " ")}</dt>
            <dd className="num text-right text-ink">{String(v)}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-3 text-xs text-faint">{String(data.source)}</div>
    </SourceCard>
  );
}

function ImpactCard({ id, data }: { id: string; data: Record<string, unknown> }) {
  const t = pick(answer).cards;
  const ticker = String(data.ticker);
  const docs = (data.documents ?? []) as { doc_type: string; title: string | null }[];
  const flags = (data.flags ?? []) as ImpactFlag[];
  const measured = typeof data.car === "number" && typeof data.z === "number";
  return (
    <SourceCard id={id}>
      <div className="pr-10 font-medium text-ink">{ticker} · {t.priceReaction}</div>
      <div className="mt-0.5 pr-10 text-muted">{docs.map((d) => d.title || docTypeLabel(d.doc_type)).join(" · ")}</div>
      <div className="mt-1 text-faint">
        {t.deliveredOn} <span className="num">{formatDate(String(data.delivered_on))}</span>
      </div>
      {measured ? (
        <div className="mt-2 flex flex-wrap items-baseline gap-x-4">
          <span className="num text-2xl font-semibold tracking-tight text-ink">{pct(data.car as number)}</span>
          <span className="num text-muted">z {signed(data.z as number)}</span>
          <span className="label">{data.significant ? t.significant : t.normal}</span>
        </div>
      ) : (
        <div className="mt-2 text-muted">{t.noHistory}</div>
      )}
      {flags.length > 0 && (
        <div className="mt-2 text-xs text-warn">{t.warning} {flags.map((f) => flagLabels()[f]?.short ?? f).join(", ")}</div>
      )}
      <Link className="link mt-3 inline-block font-medium text-accent" to={impactLink(ticker, String(data.delivered_on))}>
        {t.seeChart}
      </Link>
    </SourceCard>
  );
}

function NetworkCard({ id, data }: { id: string; data: Record<string, unknown> }) {
  const t = pick(answer).cards;
  const code = String(data.code);
  const correlations = (data.correlations ?? []) as { code: string; label: string; rho: number | null }[];
  return (
    <SourceCard id={id}>
      <div className="pr-10 font-medium text-ink">{nodeLabel(code)} · {t.marketNetwork}</div>
      <div className="mt-0.5 text-faint">
        {t.dailyCorrelation} <span className="num">{formatDate(String(data.start))}</span> {t.to}{" "}
        <span className="num">{formatDate(String(data.end))}</span>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1">
        {correlations.map((c) => (
          <div key={c.code} className="contents">
            <dt className="text-muted">{c.label}</dt>
            <dd className="num text-right text-ink">{rhoText(c.rho)}</dd>
          </div>
        ))}
      </dl>
      <Link className="link mt-3 inline-block font-medium text-accent" to={networkLink(code)}>
        {t.seeInNetwork}
      </Link>
    </SourceCard>
  );
}

function PathCard({ id, data }: { id: string; data: Record<string, unknown> }) {
  const t = pick(answer).cards;
  const path = (data.path ?? []) as string[];
  const hops = (data.hops ?? []) as { a: string; b: string; rho: number }[];
  const source = String(data.source);
  const target = String(data.target);
  return (
    <SourceCard id={id}>
      <div className="pr-10 font-medium text-ink">
        {nodeLabel(source)} → {nodeLabel(target)} · {t.contagionPath}
      </div>
      <div className="mt-2 font-mono text-xs text-ink">
        {path.map((c, i) => (
          <span key={c}>
            {i > 0 && <span className="num text-faint"> →{rhoText(hops[i - 1]?.rho)}→ </span>}
            {nodeLabel(c)}
          </span>
        ))}
      </div>
      <div className="mt-1 text-faint">
        {t.directCorrelation} <span className="num">{rhoText(data.direct_rho as number | null)}</span>
      </div>
      <Link className="link mt-3 inline-block font-medium text-accent" to={`${networkLink(target)}&de=${encodeURIComponent(source)}`}>
        {t.seeInNetwork}
      </Link>
    </SourceCard>
  );
}

function MacroCard({ id, data }: { id: string; data: Record<string, unknown> }) {
  const t = pick(answer).cards;
  const reaction = data.reaction as { car: number; z: number; significant: boolean } | null;
  const index = data.index as { car: number; z: number } | null;
  const asset = data.asset as string | null;
  return (
    <SourceCard id={id}>
      <div className="pr-10 font-medium text-ink">
        {kindLabels()[data.kind as MacroEventKind] ?? String(data.kind)} · {t.macroEvent}
      </div>
      <div className="mt-0.5 pr-10 text-muted">
        {eventTitle({
          id: String(data.id),
          kind: data.kind as MacroEventKind,
          title: String(data.title),
          size: typeof data.size === "number" ? data.size : null,
        })}
      </div>
      <div className="mt-1 text-faint">
        {t.on} <span className="num">{formatDate(String(data.day))}</span>
      </div>
      {reaction && asset ? (
        <div className="mt-2 flex flex-wrap items-baseline gap-x-4">
          <span className="num text-2xl font-semibold tracking-tight text-ink">{pct(reaction.car)}</span>
          <span className="num text-muted">
            {nodeLabel(asset)} · z {signed(reaction.z)}
          </span>
          <span className="label">{reaction.significant ? t.significant : t.normal}</span>
        </div>
      ) : (
        <div className="mt-2 text-muted">
          <span className="num">
            {String(data.significant)} {t.of} {String(data.measured)}
          </span>{" "}
          {t.sharesSignificant}
        </div>
      )}
      {index && <div className="num mt-1 text-xs text-faint">Ibovespa {pct(index.car)}</div>}
      <Link className="link mt-3 inline-block font-medium text-accent" to={eventLink(String(data.id), asset ?? undefined)}>
        {t.seeInNetwork}
      </Link>
    </SourceCard>
  );
}

function CalculationCard({ id, data }: { id: string; data: Record<string, unknown> }) {
  const t = pick(answer).cards;
  return (
    <SourceCard id={id}>
      <div className="text-muted">{t.calculation}</div>
      <div className="num mt-1 pr-10 text-ink">
        {String(data.expression)}{" "}
        <span className="font-medium">
          = {Number(data.result).toLocaleString(locale(), { maximumFractionDigits: 4 })}
        </span>
      </div>
    </SourceCard>
  );
}

export function AgentCitations({ citations }: { citations: AgentCitation[] }) {
  if (!citations.length) return null;
  return (
    <>
      {citations.map((c) => {
        switch (c.kind) {
          case "passage":
            return <PassageCard key={c.id} p={{ ...(c.data as unknown as PassageCitation), id: c.id }} />;
          case "fact":
            return <FactCard key={c.id} f={{ ...(c.data as unknown as FactCitation), id: c.id }} />;
          case "market":
            return <MarketCard key={c.id} id={c.id} data={c.data} />;
          case "impact":
            return <ImpactCard key={c.id} id={c.id} data={c.data} />;
          case "network":
            return <NetworkCard key={c.id} id={c.id} data={c.data} />;
          case "path":
            return <PathCard key={c.id} id={c.id} data={c.data} />;
          case "macro":
            return <MacroCard key={c.id} id={c.id} data={c.data} />;
          case "calculation":
            return <CalculationCard key={c.id} id={c.id} data={c.data} />;
        }
      })}
    </>
  );
}
