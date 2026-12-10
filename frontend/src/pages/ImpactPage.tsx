import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { useSearchParams } from "react-router";
import { api, pdfUrl } from "../api/client";
import type { CompanyImpact, ImpactEvent } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { ImpactChart } from "../components/ImpactChart";
import { Bone } from "../components/Skeleton";
import { COMPANIES } from "../lib/companies";
import { locale, pick } from "../i18n";
import { impact as texts } from "../i18n/impact";
import { docTypeLabel, formatDate } from "../lib/format";
import { flagLabels, pct, signed } from "../lib/impact";

function Significance({ significant }: { significant: boolean }) {
  const t = pick(texts);
  return significant ? (
    <span className="label shrink-0 border border-accent/50 bg-accent-soft px-1.5 py-px text-accent">{t.significant}</span>
  ) : (
    <span className="label shrink-0 border border-line px-1.5 py-px">{t.normal}</span>
  );
}

function EventRow({ e, active, onSelect }: { e: ImpactEvent; active: boolean; onSelect: () => void }) {
  const s = e.study;
  const t = pick(texts);
  return (
    <li>
      <button
        type="button"
        onClick={onSelect}
        aria-current={active || undefined}
        className={`grid w-full grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 border-l-2 px-4 py-3 text-left transition-colors duration-150 ${
          active ? "border-l-accent bg-surface" : "border-l-transparent hover:bg-surface"
        }`}
      >
        <span className="min-w-0">
          <span className="num text-xs text-faint">{formatDate(e.delivered_on)}</span>
          <span className="block truncate text-sm text-ink">{e.documents.map((d) => d.title || docTypeLabel(d.doc_type)).join(" · ")}</span>
          <span className="block truncate text-xs text-muted">{[...new Set(e.documents.map((d) => docTypeLabel(d.doc_type)))].join(" · ")}</span>
        </span>
        {s ? (
          <span className="text-right">
            <span className={`num block text-sm font-semibold ${s.significant ? "text-ink" : "text-muted"}`}>{pct(s.car)}</span>
            <span className="num block text-xs text-faint">z {signed(s.z)}</span>
          </span>
        ) : (
          <span className="label text-right">{t.noHistory}</span>
        )}
      </button>
    </li>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div title={hint}>
      <dt className="label">{label}</dt>
      <dd className="num mt-1 text-lg font-semibold text-ink">{value}</dd>
    </div>
  );
}

function EventDetail({ e, impact }: { e: ImpactEvent; impact: CompanyImpact }) {
  const s = e.study;
  const [first, last] = impact.method.event_window;
  const t = pick(texts);
  return (
    <section className="card enter" aria-live="polite">
      <div className="card-head flex-wrap">
        <span className="label text-ink">
          {impact.ticker} · {t.filedOn} <span className="num">{formatDate(e.delivered_on)}</span>
        </span>
        {s && <Significance significant={s.significant} />}
      </div>
      <div className="space-y-5 p-4">
        <ul className="space-y-1.5 text-sm">
          {e.documents.map((d) => (
            <li key={d.id}>
              <span className="text-muted">{docTypeLabel(d.doc_type)}:</span>{" "}
              <a className="link text-ink" href={pdfUrl(d.id, "1")} target="_blank" rel="noreferrer">
                {d.title || docTypeLabel(d.doc_type)}
              </a>
            </li>
          ))}
        </ul>

        {s ? (
          <>
            <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat
                label={`CAR [${first}, +${last}]`}
                value={pct(s.car)}
                hint={t.car}
              />
              <Stat label={t.zTest} value={signed(s.z)} hint={t.zHint(impact.method.significance_z)} />
              <Stat label={t.beta(impact.benchmark)} value={s.beta.toLocaleString(locale(), { maximumFractionDigits: 2 })} />
              <Stat label={t.dayZero} value={formatDate(s.day_zero)} hint={t.dayZeroHint} />
            </dl>

            {s.flags.length > 0 && (
              <ul className="space-y-1.5">
                {s.flags.map((f) => (
                  <li key={f} className="flex gap-2 border-l-2 border-l-warn bg-warn-soft px-3 py-2 text-sm text-ink">
                    <span aria-hidden className="text-warn">
                      ▲
                    </span>
                    <span>
                      <span className="font-medium">{t.warning}</span> {flagLabels()[f].long}
                    </span>
                  </li>
                ))}
              </ul>
            )}

            <ImpactChart path={s.path} window={impact.method.event_window} />
          </>
        ) : (
          <p className="text-sm text-muted">
            {t.notEnough}
          </p>
        )}
      </div>
    </section>
  );
}

function Method({ impact }: { impact: CompanyImpact }) {
  const m = impact.method;
  const t = pick(texts);
  return (
    <details className="card">
      <summary className="card-head cursor-pointer">
        <span className="label text-ink">{t.method}</span>
        <span className="label">{t.methodTag}</span>
      </summary>
      <div className="space-y-2 p-4 text-sm text-muted">
        {t
          .methodBody({
            estimation: m.estimation_sessions,
            gap: m.estimation_gap,
            benchmark: impact.benchmark,
            window: m.event_window,
            z: m.significance_z,
            payouts: impact.payouts_adjusted,
          })
          .map((paragraph, i) => (
            <p key={i}>{paragraph}</p>
          ))}
      </div>
    </details>
  );
}

export function ImpactPage() {
  const [params, setParams] = useSearchParams();
  const ticker = params.get("empresa") ?? COMPANIES[0].ticker;
  const impact = useQuery({ queryKey: ["impact", ticker], queryFn: () => api.impact(ticker), staleTime: 10 * 60_000 });
  const events = impact.data?.events ?? [];
  const studied = events.filter((e) => e.study);
  const chosen = params.get("evento");
  const selected = events.find((e) => e.delivered_on === chosen) ?? studied[0] ?? events[0];
  const significant = studied.filter((e) => e.study!.significant).length;
  const t = pick(texts);

  const detail = useRef<HTMLDivElement>(null);
  const select = (next: Record<string, string>) => setParams(next, { replace: true, preventScrollReset: true });
  const open = (deliveredOn: string) => {
    select({ empresa: ticker, evento: deliveredOn });
    // One column (below lg): the detail sits under the list, out of sight.
    if (window.matchMedia && !window.matchMedia("(min-width: 64rem)").matches) {
      requestAnimationFrame(() => detail.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <p className="label flex items-center gap-2">
          <span className="text-accent">●</span> {t.eyebrow}
        </p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink sm:text-[2rem]">{t.title}</h1>
        <p className="mt-1.5 max-w-2xl text-sm text-muted">
          {t.lead}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={t.company}>
        {COMPANIES.map((c) => {
          const active = c.ticker === ticker;
          return (
            <button
              key={c.ticker}
              type="button"
              aria-pressed={active}
              onClick={() => select({ empresa: c.ticker })}
              className={`border px-2.5 py-1 font-mono text-xs tracking-[0.06em] uppercase transition-colors duration-150 ${
                active ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink"
              }`}
            >
              {c.ticker} <span className="hidden normal-case sm:inline">· {c.name}</span>
            </button>
          );
        })}
      </div>

      {impact.isPending ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]" aria-busy="true">
          <Bone className="h-96" />
          <Bone className="h-96" />
        </div>
      ) : impact.isError ? (
        <ErrorMessage error={impact.error} />
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-px border border-line bg-line sm:grid-cols-4">
            {[
              [t.measured, String(studied.length)],
              [t.significantCount, String(significant)],
              [t.pricesThrough, impact.data.prices_through ? formatDate(impact.data.prices_through) : "—"],
              [t.payouts, impact.data.payouts_adjusted ? t.adjusted : t.notAdjusted],
            ].map(([label, value]) => (
              <div key={label} className="bg-panel px-4 py-3">
                <dt className="label">{label}</dt>
                <dd className="num mt-1 text-lg font-semibold text-ink">{value}</dd>
              </div>
            ))}
          </dl>

          {events.length === 0 ? (
            <div className="card px-4 py-10 text-center">
              <p className="text-ink">{t.none}</p>
              <p className="mt-1 text-sm text-muted">{t.noneHint}</p>
            </div>
          ) : (
            <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
              <section className="card">
                <div className="card-head">
                  <span className="label text-ink">{t.events}</span>
                  <span className="label">{t.newestFirst}</span>
                </div>
                <ul className="max-h-[36rem] divide-y divide-line overflow-y-auto">
                  {events.map((e) => (
                    <EventRow
                      key={e.delivered_on}
                      e={e}
                      active={e === selected}
                      onSelect={() => open(e.delivered_on)}
                    />
                  ))}
                </ul>
              </section>
              <div ref={detail} className="scroll-mt-20 space-y-6 lg:sticky lg:top-20">
                {selected && <EventDetail e={selected} impact={impact.data} />}
                <Method impact={impact.data} />
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
