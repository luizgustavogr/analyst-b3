import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api/client";
import { COMPANIES } from "../lib/companies";
import { locale, pick } from "../i18n";
import { home } from "../i18n/home";
import { quarter } from "../lib/format";

/** One card per tab of the header, in the header's order (texts in src/i18n/home.ts). */
const GUIDE_ORDER = ["/", "/perguntas", "/forum", "/impacto", "/rede", "/operacao"];

/** The front door: what the platform is, how it answers and where to start. */
export function HomePage() {
  // Same query (and cache) as the board on the Perguntas page.
  const companies = useQuery({ queryKey: ["companies"], queryFn: api.companies, staleTime: Infinity });
  const total = companies.data?.reduce((sum, c) => sum + c.documents, 0);
  const t = pick(home);

  return (
    <div className="space-y-16">
      {/* Hero: the promise on the left, a sample of the terminal on the right. */}
      <section className="grid items-center gap-10 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <p className="label flex items-center gap-2">
            <span className="text-accent">●</span> {t.hero.eyebrow}
          </p>
          <h1 className="mt-3 text-3xl leading-[1.1] font-semibold tracking-tight text-ink sm:text-[2.75rem]">
            {t.hero.titleBefore}
            <span className="text-accent">{t.hero.titleAccent}</span>
            {t.hero.titleAfter}
          </h1>
          <p className="mt-4 max-w-xl text-base leading-relaxed text-muted">
            {t.hero.lead}
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/perguntas" className="btn btn-primary">
              {t.hero.start}
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2.2} aria-hidden>
                <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="square" />
              </svg>
            </Link>
            <Link to="/operacao" className="btn btn-secondary">
              {t.hero.data}
            </Link>
          </div>
        </div>

        <figure className="card overflow-hidden border-t-2 border-t-accent" aria-label={t.sample.label}>
          <div className="card-head">
            <span className="label text-ink">{t.sample.title}</span>
            <span className="label text-pos">{t.sample.sourced}</span>
          </div>
          <div className="space-y-4 p-5">
            <p className="num text-sm text-muted">
              <span className="text-accent">&gt;</span> {t.sample.question}
            </p>
            <div>
              <div className="label">{t.sample.metric}</div>
              <div className="num mt-1 text-[2.25rem] leading-none font-semibold tracking-tight text-accent">
                {t.sample.value}
              </div>
            </div>
            <p className="text-sm leading-relaxed text-ink">
              {t.sample.before}{" "}
              <span className="num bg-accent-soft px-1 text-[0.72rem] font-medium text-accent">F1</span>
              {t.sample.after}
            </p>
            <figcaption className="label border-t border-line pt-3">
              {t.sample.caption}
            </figcaption>
          </div>
        </figure>
      </section>

      {/* A tour of the tabs. */}
      <section aria-labelledby="como-usar-plataforma">
        <h2
          id="como-usar-plataforma"
          className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line"
        >
          {t.howToUse}
        </h2>
        <ul className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {GUIDE_ORDER.map((to) => ({ to, ...t.guide[to] })).map((g) => (
            <li key={g.to} className="card flex flex-col p-5">
              <h3>
                <Link
                  to={g.to}
                  className="font-mono text-sm font-semibold tracking-[0.06em] text-accent uppercase hover:underline"
                >
                  {g.tab}
                </Link>
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink">{g.what}</p>
              <ul className="mt-3 space-y-1.5 border-t border-line pt-3 text-sm leading-relaxed text-muted">
                {g.how.map((step) => (
                  <li key={step} className="flex gap-2">
                    <span className="text-accent" aria-hidden>
                      ›
                    </span>
                    <span>{step}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </section>

      {/* How an answer is made. */}
      <section>
        <h2 className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          {t.howItWorks}
        </h2>
        <ol className="grid gap-px border border-line bg-line md:grid-cols-3">
          {t.pipeline.map((p, i) => (
            <li key={p.step} className="bg-panel p-5">
              <span className="num text-xs font-semibold text-accent">{String(i + 1).padStart(2, "0")}</span>
              <h3 className="mt-1 text-base font-semibold text-ink">{p.step}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted">{p.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* The two ways to ask. */}
      <section>
        <h2 className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          {t.twoModes}
        </h2>
        <div className="grid gap-3 md:grid-cols-2">
          {t.modes.map((m) => (
            <div key={m.name} className="card p-5">
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="font-mono text-sm font-semibold tracking-[0.06em] text-accent uppercase">{m.name}</h3>
                <span className="label">{m.cost}</span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-muted">{m.body}</p>
              <p className="num mt-4 border-t border-line pt-3 text-xs text-faint">
                <span className="text-accent">&gt;</span> {m.example}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* What is covered, with live numbers. */}
      <section>
        <h2 className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          {t.covered}
          {total !== undefined && <span className="text-faint">· {t.searchable(total.toLocaleString(locale()))}</span>}
        </h2>
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
          {COMPANIES.map((c) => {
            const stats = companies.data?.find((s) => s.tickers.includes(c.ticker));
            return (
              <li key={c.ticker} className="tile px-4 py-3">
                <div className="num text-lg font-semibold text-ink">{c.ticker}</div>
                <div className="text-sm text-muted">{c.name}</div>
                <div className="label mt-2">
                  {stats ? t.docs(stats.documents) : "–"}
                  {stats?.latest_period ? ` · ${quarter(stats.latest_period)}` : ""}
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      {/* Honest limits. */}
      <section className="card grid gap-6 p-6 md:grid-cols-[auto_1fr] md:items-center">
        <h2 className="label text-ink">{t.goodToKnow}</h2>
        <ul className="grid gap-x-8 gap-y-2 text-sm text-muted sm:grid-cols-2">
          {t.limits.map((limit) => (
            <li key={limit}>
              <span className="text-accent">›</span> {limit}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
