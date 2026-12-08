import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "../api/client";
import type { MarketNetwork } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { NetworkGraph } from "../components/NetworkGraph";
import { Bone } from "../components/Skeleton";
import { formatDate } from "../lib/format";
import {
  COLORED_COMMUNITIES,
  REFERENCES,
  communities,
  communityColor,
  nodeLabel,
  nodeName,
  ranked,
  rhoOf,
  rhoText,
  treeLinks,
} from "../lib/network";

/** The references with the article a sentence needs. */
const REFERENCE_NAMES: Record<string, string> = { BOVA11: "o Ibovespa", BRENT: "o Brent", USDBRL: "o dólar" };
const DEFAULT_ASSET = "PETR4";

function Swatch({ community }: { community: number }) {
  return (
    <span
      aria-hidden
      className="inline-block size-2.5 shrink-0 rounded-full"
      style={{
        background: communityColor(community),
        border: community === 0 ? "1.5px solid var(--muted)" : undefined,
      }}
    />
  );
}

function groupName(id: number): string {
  return id === 0 ? "Sem grupo" : `Grupo ${id}`;
}

function AssetChip({ code, rho, onSelect }: { code: string; rho?: number | null; onSelect: (c: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onSelect(code)}
      className="inline-flex items-center gap-1.5 border border-line px-2 py-0.5 font-mono text-xs text-ink transition-colors duration-150 hover:border-line-strong hover:bg-surface"
    >
      {nodeLabel(code)}
      {rho !== undefined && <span className="num text-muted">{rhoText(rho)}</span>}
    </button>
  );
}

/** A bar from the middle: right for moving together, left for opposite ways. */
function RhoBar({ rho }: { rho: number | null }) {
  const v = Math.max(-1, Math.min(1, rho ?? 0));
  return (
    <span className="relative block h-2 w-full bg-surface" aria-hidden>
      <span className="absolute inset-y-0 left-1/2 w-px bg-line-strong" />
      <span
        className="absolute inset-y-0 rounded-[2px]"
        style={{
          left: v >= 0 ? "50%" : `${50 + v * 50}%`,
          width: `${Math.abs(v) * 50}%`,
          background: v >= 0 ? "var(--viz-up)" : "var(--viz-down)",
        }}
      />
    </span>
  );
}

function AssetPanel({ net, code, onSelect }: { net: MarketNetwork; code: string; onSelect: (c: string) => void }) {
  const node = net.nodes.find((n) => n.code === code)!;
  const refs = REFERENCES.filter((r) => r !== code && net.codes.includes(r))
    .map((r) => ({ code: r, rho: rhoOf(net, code, r) }))
    .sort((a, b) => (b.rho ?? -2) - (a.rho ?? -2));
  const [top, second] = refs;
  const peers = ranked(net, code)
    .filter((p) => !REFERENCES.includes(p.code as (typeof REFERENCES)[number]))
    .slice(0, 5);
  const links = treeLinks(net, code);
  const byBetweenness = [...net.nodes].sort((a, b) => b.betweenness - a.betweenness);
  const rank = byBetweenness.findIndex((n) => n.code === code) + 1;
  const members = net.nodes.filter((n) => n.community === node.community && n.code !== code);

  return (
    <section className="card enter" aria-live="polite">
      <div className="card-head flex-wrap">
        <span className="label text-ink">
          {code}
          {nodeName(code) && <span className="normal-case text-muted"> · {nodeName(code)}</span>}
        </span>
        <span className="label flex items-center gap-1.5">
          <Swatch community={node.community} /> {groupName(node.community)}
        </span>
      </div>
      <div className="space-y-5 p-4">
        {top && top.rho !== null && (
          <div className="space-y-3">
            <p className="text-sm text-ink">
              {nodeLabel(code)} anda mais com {REFERENCE_NAMES[top.code]}{" "}
              <span className="num font-semibold">({rhoText(top.rho)})</span>
              {second && second.rho !== null && second.rho > 0 && (
                <>
                  {" "}
                  do que com {REFERENCE_NAMES[second.code]} <span className="num">({rhoText(second.rho)})</span>
                </>
              )}
              .
            </p>
            <dl className="space-y-2">
              {refs.map((r) => (
                <div key={r.code} className="grid grid-cols-[5.5rem_1fr_3.5rem] items-center gap-3">
                  <dt className="text-sm text-muted">{nodeName(r.code)}</dt>
                  <RhoBar rho={r.rho} />
                  <dd className="num text-right text-sm font-semibold text-ink">{rhoText(r.rho)}</dd>
                </div>
              ))}
            </dl>
            <p className="text-xs text-faint">
              Correlação dos retornos diários (ρ): +1 andam juntos, 0 sem relação, −1 em sentidos opostos.
            </p>
          </div>
        )}

        {peers.length > 0 && (
          <div>
            <h3 className="label">Ações que mais andam junto</h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {peers.map((p) => (
                <AssetChip key={p.code} code={p.code} rho={p.rho} onSelect={onSelect} />
              ))}
            </div>
          </div>
        )}

        <div>
          <h3 className="label">Ligações na árvore</h3>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {links.map((c) => (
              <AssetChip key={c} code={c} rho={rhoOf(net, code, c)} onSelect={onSelect} />
            ))}
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-4">
          <div title="Quantos ativos se ligam direto a este na árvore">
            <dt className="label">Ligações</dt>
            <dd className="num mt-1 text-lg font-semibold text-ink">{node.degree}</dd>
          </div>
          <div title="Em quantos caminhos entre outros dois ativos este fica no meio (betweenness)">
            <dt className="label">Centralidade</dt>
            <dd className="num mt-1 text-lg font-semibold text-ink">
              {rank}º <span className="text-sm font-normal text-muted">de {net.nodes.length}</span>
            </dd>
          </div>
        </dl>

        {node.community !== 0 && members.length > 0 && (
          <div>
            <h3 className="label">No mesmo grupo</h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {members.map((m) => (
                <AssetChip key={m.code} code={m.code} onSelect={onSelect} />
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function Legend({ net }: { net: MarketNetwork }) {
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 border-t border-line px-4 py-3 text-xs text-muted">
      <span className="flex items-center gap-1.5">
        <svg viewBox="-7 -7 14 14" className="size-3" aria-hidden>
          <circle r={5} fill="var(--faint)" />
        </svg>
        ação
      </span>
      <span className="flex items-center gap-1.5">
        <svg viewBox="-7 -7 14 14" className="size-3" aria-hidden>
          <rect x={-5} y={-5} width={10} height={10} rx={2} fill="var(--faint)" />
        </svg>
        Ibovespa
      </span>
      <span className="flex items-center gap-1.5">
        <svg viewBox="-7 -7 14 14" className="size-3" aria-hidden>
          <path d="M0,-6 L6,0 L0,6 L-6,0 Z" fill="var(--faint)" />
        </svg>
        Brent e dólar
      </span>
      <span className="flex items-center gap-1.5">
        <svg viewBox="-8 -8 16 16" className="size-3.5" aria-hidden>
          <circle r={6.5} fill="none" stroke="var(--ink)" strokeWidth={1.25} />
          <circle r={3.5} fill="var(--faint)" />
        </svg>
        empresa coberta pelo assistente
      </span>
      <span>maior = mais central · linha grossa = correlação forte</span>
      <details className="w-full sm:ml-auto sm:w-auto">
        <summary className="link cursor-pointer text-muted">Ver ligações em tabela</summary>
        <table className="num mt-2 w-full text-left">
          <thead>
            <tr className="label">
              <th className="pr-4 font-normal">Ativo</th>
              <th className="pr-4 font-normal">Ligado a</th>
              <th className="text-right font-normal">ρ</th>
            </tr>
          </thead>
          <tbody>
            {[...net.edges]
              .sort((a, b) => b.rho - a.rho)
              .map((e) => (
                <tr key={`${e.a}-${e.b}`} className="text-ink">
                  <td className="pr-4">{nodeLabel(e.a)}</td>
                  <td className="pr-4">{nodeLabel(e.b)}</td>
                  <td className="text-right">{rhoText(e.rho)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function Communities({
  net,
  active,
  onToggle,
  onSelect,
}: {
  net: MarketNetwork;
  active: number | null;
  onToggle: (id: number) => void;
  onSelect: (c: string) => void;
}) {
  return (
    <section className="card">
      <div className="card-head">
        <span className="label text-ink">Grupos que andam juntos</span>
        <span className="label">clique para destacar</span>
      </div>
      <ul className="divide-y divide-line">
        {communities(net).map((g) => (
          <li key={g.id} className={`px-4 py-3 ${active === g.id ? "bg-surface" : ""}`}>
            {g.id === 0 ? (
              <span className="label flex items-center gap-2">
                <Swatch community={0} /> {groupName(0)}
              </span>
            ) : (
              <button
                type="button"
                aria-pressed={active === g.id}
                onClick={() => onToggle(g.id)}
                className="label flex items-center gap-2 text-ink hover:underline"
              >
                <Swatch community={g.id} /> {groupName(g.id)}
                <span className="text-faint">· {g.members.length} ativos</span>
              </button>
            )}
            <div className="mt-2 flex flex-wrap gap-1.5">
              {g.members.map((m) => (
                <AssetChip key={m.code} code={m.code} onSelect={onSelect} />
              ))}
            </div>
          </li>
        ))}
      </ul>
      {communities(net).some((g) => g.id > COLORED_COMMUNITIES) && (
        <p className="border-t border-line px-4 py-2 text-xs text-faint">
          Só os {COLORED_COMMUNITIES} maiores grupos têm cor; os demais aparecem em cinza no grafo.
        </p>
      )}
    </section>
  );
}

function Method({ net }: { net: MarketNetwork }) {
  const m = net.method;
  const weak = net.modularity < 0.1;
  return (
    <details className="card">
      <summary className="card-head cursor-pointer">
        <span className="label text-ink">Como calculamos</span>
        <span className="label">árvore geradora mínima · Louvain</span>
      </summary>
      <div className="space-y-2 p-4 text-sm text-muted">
        <p>
          Entram as {m.top_shares} ações mais negociadas na janela (uma classe por empresa, presentes em ao menos{" "}
          {Math.round(m.min_presence * 100)}% dos pregões), sempre com as empresas cobertas pelo assistente, mais o BOVA11 no
          lugar do Ibovespa, o petróleo Brent e o dólar. Para cada par calculamos a correlação dos retornos diários nos últimos{" "}
          {m.window_sessions} pregões, com ao menos {m.min_overlap} dias em comum. Variações acima de{" "}
          {Math.round(m.max_daily_move * 100)}% num dia (grupamentos, desdobramentos) são descartadas.
        </p>
        <p>
          A correlação vira uma distância (√(2(1 − ρ)), de Mantegna) e a <b className="text-ink">árvore geradora mínima</b> liga
          todos os ativos usando só os pares mais próximos, sem ciclos: cada ativo fica pendurado em quem mais anda com ele. Os{" "}
          <b className="text-ink">grupos</b> saem do algoritmo de Louvain sobre as correlações positivas; a{" "}
          <b className="text-ink">centralidade</b> conta em quantos caminhos da árvore o ativo fica no meio.
        </p>
        <p>
          A modularidade Q mede quão separados os grupos estão (0 a 1).{" "}
          {weak
            ? `Aqui ela é baixa (${net.modularity.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}): no período quase tudo andou junto com o mercado, então leia os grupos como tendências, não como blocos isolados.`
            : "Acima de 0,3 os grupos já são bem distintos."}
        </p>
        <p>
          Limitações: o BOVA11 contém as próprias ações, o que puxa as correlações com ele para cima; o dólar é a PTAX do Banco
          Central, fixada por volta das 13h, e não o fechamento; o minério de ferro ficou de fora por falta de série diária
          pública e gratuita. Correlação é associação, não causa, e muda com o tempo. Não é recomendação de investimento.
        </p>
        <p>Fontes: COTAHIST da B3, Brent da EIA (via FRED) e PTAX do Banco Central (SGS).</p>
      </div>
    </details>
  );
}

export function NetworkPage() {
  const [params, setParams] = useSearchParams();
  const [community, setCommunity] = useState<number | null>(null);
  const query = useQuery({ queryKey: ["network"], queryFn: api.network, staleTime: 30 * 60_000 });
  const net = query.data;
  const asked = params.get("ativo")?.toUpperCase() ?? DEFAULT_ASSET;
  const selected = net ? (net.codes.includes(asked) ? asked : net.codes.includes(DEFAULT_ASSET) ? DEFAULT_ASSET : net.codes[0]) : null;
  const hub = net ? [...net.nodes].sort((a, b) => b.degree - a.degree)[0] : undefined;

  const detail = useRef<HTMLDivElement>(null);
  const select = (code: string) => {
    setCommunity(null);
    setParams({ ativo: code }, { replace: true, preventScrollReset: true });
    // One column (below lg): the detail sits under the graph, out of sight.
    if (window.matchMedia && !window.matchMedia("(min-width: 64rem)").matches) {
      requestAnimationFrame(() => detail.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <p className="label flex items-center gap-2">
          <span className="text-accent">●</span> Correlação · árvore geradora mínima
        </p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink sm:text-[2rem]">Rede do mercado</h1>
        <p className="mt-1.5 max-w-2xl text-sm text-muted">
          Quem anda com quem na bolsa: as ações mais negociadas, o Ibovespa, o petróleo e o dólar, ligados pelos pares que mais se
          movem juntos no último ano.
        </p>
      </div>

      {query.isPending ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]" aria-busy="true">
          <Bone className="h-[28rem]" />
          <Bone className="h-[28rem]" />
        </div>
      ) : query.isError ? (
        <ErrorMessage error={query.error} />
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-px border border-line bg-line sm:grid-cols-4">
            {[
              ["Ativos", String(net!.nodes.length), undefined],
              ["Janela", `${formatDate(net!.start)} – ${formatDate(net!.end)}`, `${net!.sessions} pregões`],
              ["Centro da árvore", hub ? nodeLabel(hub.code) : "—", hub ? `${hub.degree} ligações diretas` : undefined],
              [
                "Modularidade Q",
                net!.modularity.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
                "Quão separados estão os grupos, de 0 a 1",
              ],
            ].map(([label, value, hint]) => (
              <div key={label} className="bg-panel px-4 py-3" title={hint}>
                <dt className="label">{label}</dt>
                <dd className="num mt-1 text-lg font-semibold text-ink max-sm:text-base">{value}</dd>
              </div>
            ))}
          </dl>

          <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <div className="space-y-6">
              <section className="card">
                <div className="card-head">
                  <span className="label text-ink">Árvore de correlações</span>
                  <span className="label">clique num ativo</span>
                </div>
                <NetworkGraph net={net!} selected={selected} community={community} onSelect={select} />
                <Legend net={net!} />
              </section>
              <Communities
                net={net!}
                active={community}
                onToggle={(id) => setCommunity((c) => (c === id ? null : id))}
                onSelect={select}
              />
            </div>
            <div ref={detail} className="scroll-mt-20 space-y-6 lg:sticky lg:top-20">
              {selected && <AssetPanel net={net!} code={selected} onSelect={select} />}
              <Method net={net!} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
