import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import type { Job, PanelStatus } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { JOB_RESULT_LABELS, STATUS_LABELS, formatDateTime } from "../lib/format";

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
const TOKEN_KEY = "analista-b3-admin-token";

/** The admin token lives in sessionStorage: it is gone when the tab closes. */
function useAdminToken() {
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY) ?? "");
  return [
    token,
    (value: string) => {
      sessionStorage.setItem(TOKEN_KEY, value);
      setToken(value);
    },
  ] as const;
}

function JobRow({ job }: { job: Job }) {
  const result = job.payload.result;
  return (
    <tr className="border-t border-slate-100">
      <td className="py-2 pr-3 text-slate-500">{formatDateTime(job.created_at)}</td>
      <td className="py-2 pr-3">{job.payload.years?.join(", ")}</td>
      <td className="py-2 pr-3">{STATUS_LABELS[job.status] ?? job.status}</td>
      <td className="py-2 text-xs text-slate-500">
        {job.error
          ? job.error.slice(0, 120)
          : result
            ? Object.entries(result)
                .map(([k, v]) => `${JOB_RESULT_LABELS[k] ?? k}: ${v}`)
                .join(" · ")
            : ""}
      </td>
    </tr>
  );
}

export function OpsPage() {
  const queryClient = useQueryClient();
  const [token, setToken] = useAdminToken();
  const [years, setYears] = useState(() => String(new Date().getFullYear()));

  const summary = useQuery({ queryKey: ["summary"], queryFn: api.summary });
  const jobs = useQuery({
    queryKey: ["jobs"],
    queryFn: api.jobs,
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

  const types = [...new Set(summary.data?.map((r) => r.doc_type))];
  const count = (type: string, status: string) =>
    summary.data?.find((r) => r.doc_type === type && r.status === status)?.count ?? 0;

  return (
    <div className="space-y-8">
      <section>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Documentos no pipeline</h2>
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                <th className="px-3 py-2">Tipo</th>
                {STATUSES.map((s) => (
                  <th key={s} className="px-3 py-2 text-right" title={STATUS_HINTS[s]}>
                    {STATUS_LABELS[s]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {types.map((t) => (
                <tr key={t} className="border-t border-slate-100">
                  <td className="px-3 py-2 text-slate-800">{t}</td>
                  {STATUSES.map((s) => (
                    <td
                      key={s}
                      className={`px-3 py-2 text-right ${s === "failed" && count(t, s) ? "font-semibold text-red-700" : "text-slate-600"}`}
                    >
                      {count(t, s) || "–"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          “Versão antiga” e “Só arquivado” ficam paradas de propósito; as demais colunas antes de
          “Pesquisável” ainda vão andar. Passe o mouse nos títulos para ver o que cada uma significa.
        </p>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Ações</h2>
        <label className="block text-sm text-slate-600">
          Token de administrador (ADMIN_TOKEN do .env)
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="mt-1 block w-full max-w-md rounded-lg border border-slate-300 p-2"
            autoComplete="off"
          />
        </label>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm text-slate-600">
            Anos
            <input
              value={years}
              onChange={(e) => setYears(e.target.value)}
              className="mt-1 block w-32 rounded-lg border border-slate-300 p-2"
            />
          </label>
          <button
            type="button"
            disabled={!token || ingest.isPending}
            onClick={() => ingest.mutate()}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-40"
          >
            Coletar da CVM
          </button>
          <button
            type="button"
            disabled={!token || retry.isPending}
            onClick={() => retry.mutate()}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700 disabled:opacity-40"
          >
            Reprocessar falhas
          </button>
        </div>
        {ingest.isError && <ErrorMessage error={ingest.error} />}
        {retry.isError && <ErrorMessage error={retry.error} />}
        {retry.data && (
          <p className="text-sm text-slate-600">
            {retry.data.retried} reenviado(s), {retry.data.not_retryable} sem reprocessamento possível.
          </p>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Últimas coletas</h2>
        <table className="w-full text-sm">
          <thead className="text-left text-slate-600">
            <tr>
              <th className="py-2 pr-3">Início</th>
              <th className="py-2 pr-3">Anos</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2">Resultado</th>
            </tr>
          </thead>
          <tbody>
            {jobs.data?.map((j) => (
              <JobRow key={j.id} job={j} />
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
