import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import type { DataSource, Job, PanelStatus, SourceStatus } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { ADMIN_TOKEN_KEY } from "../lib/adminToken";
import { Legend, PipelineChart } from "../components/PipelineChart";
import { Bone } from "../components/Skeleton";
import { QuotaTile, StatTile } from "../components/StatTile";
import { splitByType } from "../lib/pipeline";
import { pick } from "../i18n";
import { ops } from "../i18n/ops";
import { docTypeLabel, jobResultLabels, statusLabels, formatDate, formatDateTime } from "../lib/format";

const STATUSES: PanelStatus[] = [
  "pending",
  "downloaded",
  "parsed",
  "embedded",
  "failed",
  "duplicate",
  "superseded",
  "archived",
];


/** The admin token lives in sessionStorage: it is gone when the tab closes. */
function useAdminToken() {
  const [token, setToken] = useState(() => sessionStorage.getItem(ADMIN_TOKEN_KEY) ?? "");
  return [
    token,
    (value: string) => {
      sessionStorage.setItem(ADMIN_TOKEN_KEY, value);
      setToken(value);
    },
  ] as const;
}

const JOB_BADGE: Record<Job["status"], string> = {
  queued: "bg-surface text-muted",
  running: "bg-accent-soft text-accent",
  succeeded: "bg-pos-soft text-pos",
  failed: "bg-danger-soft text-danger",
};

function JobItem({ job }: { job: Job }) {
  const result = Object.entries(job.payload.result ?? {});
  return (
    <li className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-start sm:gap-6">
      <div className="flex shrink-0 items-center gap-3 whitespace-nowrap sm:w-80">
        <span className="num text-sm text-ink">{formatDateTime(job.created_at)}</span>
        <span className="text-xs text-muted">{job.payload.years?.join(", ")}</span>
        <span className={`ml-auto label inline-flex items-center gap-1.5 px-2 py-0.5 sm:ml-0 ${JOB_BADGE[job.status]}`}>
          {job.status === "running" && <span className="spinner !size-2.5" aria-hidden />}
          {statusLabels()[job.status] ?? job.status}
        </span>
      </div>
      {job.error ? (
        <p className="text-xs text-danger">{job.error.slice(0, 160)}</p>
      ) : job.status === "failed" ? (
        // The API sends the error detail only with the admin token (it can name
        // internal hosts and tables).
        <p className="text-xs text-muted">{pick(ops).errorDetail}</p>
      ) : (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {result.map(([k, v]) => (
            <li key={k} className="tabular-nums">{`${jobResultLabels()[k] ?? k}: ${v}`}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

const field =
  "mt-1 block w-full rounded-md border border-line-strong bg-panel p-2 text-ink transition-colors duration-150 focus:border-accent focus:outline-none";

const SOURCE_STATUS: Record<SourceStatus, { icon: string; tone: string }> = {
  ok: { icon: "●", tone: "text-pos" },
  late: { icon: "▲", tone: "text-danger" },
  empty: { icon: "○", tone: "text-muted" },
};

function SourceRow({ s }: { s: DataSource }) {
  const st = SOURCE_STATUS[s.status];
  const t = pick(ops);
  // The API names sources in Portuguese; other languages map them by id.
  const own = t.sources[s.id] ?? s;
  return (
    <li className="grid gap-x-6 gap-y-1 px-4 py-3 sm:grid-cols-[1.4fr_1fr_1fr_auto] sm:items-center">
      <div>
        <div className="text-sm text-ink">{own.name}</div>
        <div className="text-xs text-muted">{own.provider}</div>
      </div>
      <div className="text-sm">
        {s.latest ? (
          <>
            <span className="num text-ink">{formatDate(s.latest)}</span>{" "}
            <span className="text-xs text-muted">· {t.age(s.age_days ?? 0)}</span>
          </>
        ) : (
          <span className="text-muted">{t.noData}</span>
        )}
      </div>
      <div className="text-xs text-muted" title={t.lateIf(s.max_age_days)}>
        {own.task} · {t.tolerates(s.max_age_days)}
      </div>
      <div className={`label flex items-center gap-1.5 ${st.tone}`}>
        <span aria-hidden>{st.icon}</span>
        {t.sourceStatus[s.status]}
      </div>
    </li>
  );
}

/** Every automatic collection, with its newest data: a failed one shows up here, not only in the logs. */
function SourcesSection() {
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const late = sources.data?.sources.filter((s) => s.status !== "ok").length ?? 0;
  const t = pick(ops);
  return (
    <section aria-labelledby="fontes">
      <h2 id="fontes" className="label flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
        {t.health}
      </h2>
      <p className="mt-1 text-sm text-muted">
        {t.healthLead}{" "}
        {sources.data &&
          (late ? t.needAttention(late) : t.allOk)}
      </p>
      {sources.isError && <ErrorMessage error={sources.error} />}
      <ul className="card mt-4 divide-y divide-line" aria-label={t.sourcesLabel}>
        {sources.isPending &&
          Array.from({ length: 4 }, (_, i) => (
            <li key={i} className="flex gap-6 px-4 py-4">
              <Bone className="h-4 w-40" />
              <Bone className="h-4 flex-1" />
            </li>
          ))}
        {sources.data?.sources.map((s) => (
          <SourceRow key={s.id} s={s} />
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">
        {t.tolerance}
      </p>
    </section>
  );
}

export function OpsPage() {
  const queryClient = useQueryClient();
  const [token, setToken] = useAdminToken();
  const [years, setYears] = useState(() => String(new Date().getFullYear()));
  const t = pick(ops);

  const summary = useQuery({ queryKey: ["summary"], queryFn: api.summary });
  const jobs = useQuery({
    // The token is in the key: pasting it refetches the jobs with their error detail.
    queryKey: ["jobs", token],
    queryFn: () => api.jobs(token),
    // Poll only while something is running.
    refetchInterval: (q) =>
      q.state.data?.some((j) => j.status === "queued" || j.status === "running") ? 5_000 : false,
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    void queryClient.invalidateQueries({ queryKey: ["summary"] });
  };
  const ingest = useMutation({
    mutationFn: () =>
      api.ingest(
        years.split(/[\s,]+/).filter(Boolean).map(Number),
        token,
      ),
    onSuccess: refresh,
  });
  const retry = useMutation({ mutationFn: () => api.retryFailed(token), onSuccess: refresh });

  const split = splitByType(summary.data ?? []);
  const totals = split.totals;
  const types = split.types.map((row) => row.docType);
  const count = (type: string, status: string) =>
    summary.data?.find((r) => r.doc_type === type && r.status === status)?.count ?? 0;

  return (
    <div className="space-y-12">
      <section>
        <p className="label flex items-center gap-2">
          <span className="text-pos">●</span> {t.eyebrow}
        </p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink sm:text-[2rem]">{t.title}</h1>
        <p className="mt-1 text-sm text-muted">
          {t.lead}
        </p>

        {/* Headline numbers. */}
        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {summary.isPending ? (
            Array.from({ length: 4 }, (_, i) => (
              <div key={i} className="card space-y-3 p-4">
                <Bone className="h-3.5 w-24" />
                <Bone className="h-8 w-16" />
                <Bone className="h-3 w-28" />
              </div>
            ))
          ) : (
            <>
              <StatTile label={t.searchable} value={totals.searchable} note={t.ofCollected(totals.total)} />
              <StatTile
                label={t.inProgress}
                value={totals.progress}
                note={totals.progress ? t.stillMoving : t.emptyQueue}
              />
              <StatTile
                label={t.failed}
                value={totals.failed}
                note={totals.failed ? t.useRetry : t.noFailures}
                alert={totals.failed > 0}
              />
              <QuotaTile />
            </>
          )}
        </div>

        <div className="card mt-3 p-5">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-3">
            <h2 className="label text-ink">{t.byType}</h2>
            <Legend />
          </div>
          {summary.isPending ? (
            <div className="space-y-5">
              {Array.from({ length: 4 }, (_, i) => (
                <div key={i} className="space-y-2">
                  <Bone className="h-3.5 w-1/3" />
                  <Bone className="h-2 w-full" />
                </div>
              ))}
            </div>
          ) : (
            <PipelineChart types={split.types} />
          )}
        </div>

        <h2 className="label mt-8 mb-3 text-ink">{t.byStage}</h2>

        {/* Wide screens: one table, a column per stage. */}
        <div className="card hidden overflow-x-auto sm:block">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-3 font-medium">{t.type}</th>
                {STATUSES.map((s) => (
                  <th key={s} className="px-3 py-3 text-right font-medium" title={t.statusHints[s]}>
                    {statusLabels()[s]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {types.map((type) => (
                <tr key={type} className="border-t border-line first:border-t-0">
                  <td className="px-4 py-3 text-ink">{docTypeLabel(type)}</td>
                  {STATUSES.map((s) => {
                    const n = count(type, s);
                    const tone =
                      !n ? "text-line-strong" : s === "failed" ? "font-semibold text-danger" : s === "embedded" ? "font-medium text-ink" : "text-muted";
                    return (
                      <td key={s} className={`num px-3 py-3 text-right ${tone}`}>
                        {n || "–"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Phones: a card per type, only the stages that hold documents. */}
        <ul className="space-y-3 sm:hidden">
          {types.map((type) => (
            <li key={type} className="card p-4">
              <div className="text-sm font-medium text-ink">{docTypeLabel(type)}</div>
              <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                {STATUSES.filter((s) => count(type, s)).map((s) => (
                  <div key={s} className="contents">
                    <dt className={s === "failed" ? "text-danger" : "text-muted"}>{statusLabels()[s]}</dt>
                    <dd className="num text-right text-ink">{count(type, s)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>

        <p className="mt-3 text-xs text-muted">
          {t.parkedNote}
          <span className="hidden sm:inline">{t.hoverNote}</span>
        </p>
      </section>

      <SourcesSection />

      <section>
        <h2 className="label flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">{t.actions}</h2>
        <p className="mt-1 text-sm text-muted">{t.actionsLead}</p>
        <div className="card mt-4 space-y-4 p-5">
          <label className="block max-w-md text-sm text-muted">
            {t.token}
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className={field}
              autoComplete="off"
            />
          </label>
          <div className="flex flex-wrap items-end gap-3">
            <label className="w-32 text-sm text-muted">
              {t.years}
              <input value={years} onChange={(e) => setYears(e.target.value)} className={`${field} num`} />
            </label>
            <button
              type="button"
              disabled={!token || ingest.isPending}
              onClick={() => ingest.mutate()}
              className="btn btn-dark"
            >
              {t.collect}
            </button>
            <button
              type="button"
              disabled={!token || retry.isPending}
              onClick={() => retry.mutate()}
              className="btn btn-secondary"
            >
              {t.retry}
            </button>
          </div>
          {ingest.isError && <ErrorMessage error={ingest.error} />}
          {retry.isError && <ErrorMessage error={retry.error} />}
          {ingest.isSuccess && (
            <p className="text-sm text-accent">{t.queued}</p>
          )}
          {retry.data && (
            <p className="text-sm text-muted">
              {t.retried(retry.data.retried, retry.data.not_retryable)}
            </p>
          )}
        </div>
      </section>

      <section>
        <h2 className="label flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">{t.latestJobs}</h2>
        <ul className="card mt-4 divide-y divide-line">
          {jobs.isPending &&
            Array.from({ length: 3 }, (_, i) => (
              <li key={i} className="flex gap-6 px-4 py-4">
                <Bone className="h-4 w-40" />
                <Bone className="h-4 flex-1" />
              </li>
            ))}
          {jobs.data?.map((j) => (
            <JobItem key={j.id} job={j} />
          ))}
        </ul>
      </section>
    </div>
  );
}
