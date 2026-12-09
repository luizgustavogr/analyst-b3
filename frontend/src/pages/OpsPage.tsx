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
import { JOB_RESULT_LABELS, STATUS_LABELS, formatDate, formatDateTime } from "../lib/format";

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

// What each column means, shown on hover.
const STATUS_HINTS: Record<PanelStatus, string> = {
  pending: "Listado na CVM, PDF ainda não baixado",
  downloaded: "PDF guardado, esperando o parsing",
  parsed: "Dividido em trechos, esperando os embeddings",
  embedded: "Entra nas buscas das respostas",
  failed: "Parou com erro: use Reprocessar falhas",
  duplicate: "Mesmo arquivo de outro documento: não é processado de novo",
  superseded: "Versão antiga, substituída por um reenvio à CVM: só a mais recente é lida",
  archived: "Tipo guardado mas não processado (apresentações: muitos slides, pouco texto)",
};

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
          {STATUS_LABELS[job.status] ?? job.status}
        </span>
      </div>
      {job.error ? (
        <p className="text-xs text-danger">{job.error.slice(0, 160)}</p>
      ) : job.status === "failed" ? (
        // The API sends the error detail only with the admin token (it can name
        // internal hosts and tables).
        <p className="text-xs text-muted">Detalhes do erro com o token de administrador.</p>
      ) : (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {result.map(([k, v]) => (
            <li key={k} className="tabular-nums">{`${JOB_RESULT_LABELS[k] ?? k}: ${v}`}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

const field =
  "mt-1 block w-full rounded-md border border-line-strong bg-panel p-2 text-ink transition-colors duration-150 focus:border-accent focus:outline-none";

const SOURCE_STATUS: Record<SourceStatus, { label: string; icon: string; tone: string }> = {
  ok: { label: "Em dia", icon: "●", tone: "text-pos" },
  late: { label: "Atrasada", icon: "▲", tone: "text-danger" },
  empty: { label: "Sem dados", icon: "○", tone: "text-muted" },
};

function age(days: number): string {
  return days === 0 ? "hoje" : days === 1 ? "ontem" : `há ${days} dias`;
}

function SourceRow({ s }: { s: DataSource }) {
  const st = SOURCE_STATUS[s.status];
  return (
    <li className="grid gap-x-6 gap-y-1 px-4 py-3 sm:grid-cols-[1.4fr_1fr_1fr_auto] sm:items-center">
      <div>
        <div className="text-sm text-ink">{s.name}</div>
        <div className="text-xs text-muted">{s.provider}</div>
      </div>
      <div className="text-sm">
        {s.latest ? (
          <>
            <span className="num text-ink">{formatDate(s.latest)}</span>{" "}
            <span className="text-xs text-muted">· {age(s.age_days ?? 0)}</span>
          </>
        ) : (
          <span className="text-muted">nenhum dado</span>
        )}
      </div>
      <div className="text-xs text-muted" title={`Atrasada se o dado mais recente passar de ${s.max_age_days} dias`}>
        {s.task} · tolera {s.max_age_days} {s.max_age_days === 1 ? "dia" : "dias"}
      </div>
      <div className={`label flex items-center gap-1.5 ${st.tone}`}>
        <span aria-hidden>{st.icon}</span>
        {st.label}
      </div>
    </li>
  );
}

/** Every automatic collection, with its newest data: a failed one shows up here, not only in the logs. */
function SourcesSection() {
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const late = sources.data?.sources.filter((s) => s.status !== "ok").length ?? 0;
  return (
    <section aria-labelledby="fontes">
      <h2 id="fontes" className="label flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
        Saúde das coletas
      </h2>
      <p className="mt-1 text-sm text-muted">
        A data do dado mais recente de cada fonte automática.{" "}
        {sources.data &&
          (late
            ? `${late} ${late === 1 ? "fonte precisa" : "fontes precisam"} de atenção: veja os logs do worker-collect.`
            : "Todas em dia.")}
      </p>
      {sources.isError && <ErrorMessage error={sources.error} />}
      <ul className="card mt-4 divide-y divide-line" aria-label="Fontes">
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
        Cada fonte tem sua tolerância: a B3 não abre em fins de semana e feriados, o FRED publica o Brent com dias de atraso,
        Dalian para nos feriados chineses e o Copom se reúne a cada ~45 dias.
      </p>
    </section>
  );
}

export function OpsPage() {
  const queryClient = useQueryClient();
  const [token, setToken] = useAdminToken();
  const [years, setYears] = useState(() => String(new Date().getFullYear()));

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
  const types = split.types.map((t) => t.docType);
  const count = (type: string, status: string) =>
    summary.data?.find((r) => r.doc_type === type && r.status === status)?.count ?? 0;

  return (
    <div className="space-y-12">
      <section>
        <p className="label flex items-center gap-2">
          <span className="text-pos">●</span> Pipeline de ingestão · CVM
        </p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink sm:text-[2rem]">Operação</h1>
        <p className="mt-1 text-sm text-muted">
          Onde cada documento da CVM está no caminho até entrar nas buscas.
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
              <StatTile label="Pesquisáveis" value={totals.searchable} note={`de ${totals.total} documentos coletados`} />
              <StatTile
                label="Em andamento"
                value={totals.progress}
                note={totals.progress ? "ainda vão andar no pipeline" : "nada na fila"}
              />
              <StatTile
                label="Com falha"
                value={totals.failed}
                note={totals.failed ? "use Reprocessar falhas" : "nenhuma falha"}
                alert={totals.failed > 0}
              />
              <QuotaTile />
            </>
          )}
        </div>

        <div className="card mt-3 p-5">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-3">
            <h2 className="label text-ink">Etapas por tipo de documento</h2>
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

        <h2 className="label mt-8 mb-3 text-ink">Por etapa</h2>

        {/* Wide screens: one table, a column per stage. */}
        <div className="card hidden overflow-x-auto sm:block">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr className="border-b border-line">
                <th className="px-4 py-3 font-medium">Tipo</th>
                {STATUSES.map((s) => (
                  <th key={s} className="px-3 py-3 text-right font-medium" title={STATUS_HINTS[s]}>
                    {STATUS_LABELS[s]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {types.map((t) => (
                <tr key={t} className="border-t border-line first:border-t-0">
                  <td className="px-4 py-3 text-ink">{t}</td>
                  {STATUSES.map((s) => {
                    const n = count(t, s);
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
          {types.map((t) => (
            <li key={t} className="card p-4">
              <div className="text-sm font-medium text-ink">{t}</div>
              <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                {STATUSES.filter((s) => count(t, s)).map((s) => (
                  <div key={s} className="contents">
                    <dt className={s === "failed" ? "text-danger" : "text-muted"}>{STATUS_LABELS[s]}</dt>
                    <dd className="num text-right text-ink">{count(t, s)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>

        <p className="mt-3 text-xs text-muted">
          “Versão antiga” e “Só arquivado” ficam paradas de propósito; as etapas antes de
          “Pesquisável” ainda vão andar.
          <span className="hidden sm:inline"> Passe o mouse nos títulos para ver o que cada uma significa.</span>
        </p>
      </section>

      <SourcesSection />

      <section>
        <h2 className="label flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">Ações</h2>
        <p className="mt-1 text-sm text-muted">Pedem o ADMIN_TOKEN do .env, guardado só nesta aba.</p>
        <div className="card mt-4 space-y-4 p-5">
          <label className="block max-w-md text-sm text-muted">
            Token de administrador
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
              Anos
              <input value={years} onChange={(e) => setYears(e.target.value)} className={`${field} num`} />
            </label>
            <button
              type="button"
              disabled={!token || ingest.isPending}
              onClick={() => ingest.mutate()}
              className="btn btn-dark"
            >
              Coletar da CVM
            </button>
            <button
              type="button"
              disabled={!token || retry.isPending}
              onClick={() => retry.mutate()}
              className="btn btn-secondary"
            >
              Reprocessar falhas
            </button>
          </div>
          {ingest.isError && <ErrorMessage error={ingest.error} />}
          {retry.isError && <ErrorMessage error={retry.error} />}
          {ingest.isSuccess && (
            <p className="text-sm text-accent">Coleta enfileirada: acompanhe abaixo.</p>
          )}
          {retry.data && (
            <p className="text-sm text-muted">
              {retry.data.retried} reenviado(s), {retry.data.not_retryable} sem reprocessamento possível.
            </p>
          )}
        </div>
      </section>

      <section>
        <h2 className="label flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">Últimas coletas</h2>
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
