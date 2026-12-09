import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "../api/client";
import type { MacroEvent, MacroEventKind, MacroEvents, MarketNetwork } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { NetworkGraph } from "../components/NetworkGraph";
import { Bone } from "../components/Skeleton";
import { FLAG_TEXT, KIND_LABELS, reactionsOf } from "../lib/events";
import { formatDate } from "../lib/format";
import { pct, signed } from "../lib/impact";
import {
  COLORED_COMMUNITIES,
  REFERENCES,
  communities,
  communityColor,
  edgeRho,
  nodeLabel,
  nodeName,
  ranked,
  rhoOf,
  rhoText,
  treeLinks,
  treePath,
} from "../lib/network";

/** The references with the article a sentence needs. */
const REFERENCE_NAMES: Record<string, string> = {
  BOVA11: "o Ibovespa",
  BRENT: "o Brent",
  USDBRL: "o dólar",
  IRONORE: "o minério de ferro",
};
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
        Brent, dólar e minério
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

function Method({ net, events }: { net: MarketNetwork; events?: MacroEvents }) {
  const m = net.method;
  const e = events?.method;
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
          lugar do Ibovespa, o petróleo Brent, o dólar e o minério de ferro. Para cada par calculamos a correlação dos retornos diários nos últimos{" "}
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
          Central, fixada por volta das 13h, e não o fechamento; o minério é o contrato principal da bolsa de Dalian, em yuan, que fecha
          antes da abertura da B3, some nos feriados chineses e pode dar um degrau quando o vencimento principal muda. Correlação é associação, não causa, e muda com o tempo. Não é recomendação de investimento.
        </p>
        <p>
          O <b className="text-ink">caminho de contágio</b> é o trajeto pela árvore (Dijkstra com a distância de Mantegna; numa árvore
          ele é único). No grafo completo o caminho mais curto seria sempre a ligação direta, então é a árvore que mostra a cadeia
          dos pares mais próximos.
        </p>
        {e && (
          <p>
            <b className="text-ink">Eventos macro</b>, atualizados todo dia: reuniões do Copom (API do Banco Central; o comunicado sai
            depois do fechamento, então o dia 0 é o pregão seguinte), choques do Brent, do dólar e do minério (≥ {e.shock_sigmas} desvios dos{" "}
            {e.shock_lookback} retornos anteriores) e picos de notícias sobre o Brasil no GDELT (≥ {e.news_sigmas} desvios acima
            dos {e.news_lookback} dias anteriores). Choques e picos em dias seguidos contam como um só. A reação de cada ativo é o
            retorno além da sua própria média (modelo de média constante, {e.estimation_sessions} pregões), somado em [
            {e.event_window[0]}, +{e.event_window[1]}]; |z| ≥ {e.significance_z} é significativo. Sem descontar o mercado: um
            choque que derruba a bolsa toda aparece em todas as ações. O GDELT codifica notícias de forma automática e erra às
            vezes (ex.: uma cidade chamada Brazil nos EUA); por isso só contam picos de volume, nunca uma notícia isolada.
          </p>
        )}
        <p>
          Fontes: COTAHIST da B3, Brent da EIA (via FRED), PTAX e Copom do Banco Central, minério da bolsa de Dalian (via
          Sina Finance) e eventos do GDELT Project.
        </p>
      </div>
    </details>
  );
}

const ORIGINS = ["BRENT", "USDBRL", "IRONORE", "BOVA11"] as const;

/** From a shock's origin to the selected asset, along the tree. */
function PathPanel({
  net,
  from,
  to,
  onFrom,
  onSelect,
}: {
  net: MarketNetwork;
  from: string | null;
  to: string;
  onFrom: (code: string | null) => void;
  onSelect: (c: string) => void;
}) {
  const path = from ? treePath(net, from, to) : null;
  const hops = path ? path.slice(1).map((b, i) => ({ a: path[i], b, rho: edgeRho(net, path[i], b) ?? 0 })) : [];
  const weakest = hops.length ? hops.reduce((w, h) => (h.rho < w.rho ? h : w)) : null;
  return (
    <section className="card">
      <div className="card-head flex-wrap">
        <span className="label text-ink">Caminho de contágio</span>
        <span className="label">até {nodeLabel(to)}</span>
      </div>
      <div className="space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Origem do choque">
          <span className="label mr-1">De</span>
          {ORIGINS.filter((o) => o !== to && net.codes.includes(o)).map((o) => (
            <button
              key={o}
              type="button"
              aria-pressed={from === o}
              onClick={() => onFrom(from === o ? null : o)}
              className={`border px-2 py-0.5 font-mono text-xs transition-colors duration-150 ${
                from === o ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink"
              }`}
            >
              {nodeName(o)}
            </button>
          ))}
          <select
            aria-label="Outra origem"
            value={from && !ORIGINS.includes(from as (typeof ORIGINS)[number]) ? from : ""}
            onChange={(e) => onFrom(e.target.value || null)}
            className="border border-line bg-panel px-1.5 py-0.5 font-mono text-xs text-muted"
          >
            <option value="">outro ativo…</option>
            {[...net.codes]
              .filter((c) => c !== to && !ORIGINS.includes(c as (typeof ORIGINS)[number]))
              .sort()
              .map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
          </select>
        </div>

        {!from ? (
          <p className="text-sm text-muted">
            Escolha de onde parte o choque para ver por quais ativos ele passaria até {nodeLabel(to)}, pelos pares que mais andam
            juntos.
          </p>
        ) : !path ? (
          <p className="text-sm text-muted">
            {nodeLabel(from)} e {nodeLabel(to)} não estão ligados na árvore.
          </p>
        ) : (
          <>
            <ol className="flex flex-wrap items-center gap-x-1 gap-y-2" aria-label="Caminho">
              {path.map((c, i) => (
                <li key={c} className="flex items-center gap-1">
                  {i > 0 && (
                    <span className="num px-0.5 text-[11px] text-faint" aria-label={`ρ ${rhoText(hops[i - 1].rho)}`}>
                      →{rhoText(hops[i - 1].rho)}→
                    </span>
                  )}
                  <AssetChip code={c} onSelect={onSelect} />
                </li>
              ))}
            </ol>
            <dl className="grid grid-cols-2 gap-4">
              <div title="A ligação de menor correlação no caminho: por ela passa menos do choque">
                <dt className="label">Elo mais fraco</dt>
                <dd className="num mt-1 text-sm font-semibold text-ink">
                  {nodeLabel(weakest!.a)}–{nodeLabel(weakest!.b)} {rhoText(weakest!.rho)}
                </dd>
              </div>
              <div title="Correlação entre as duas pontas, sem passar pela árvore">
                <dt className="label">Correlação direta</dt>
                <dd className="num mt-1 text-sm font-semibold text-ink">{rhoText(rhoOf(net, from, to))}</dd>
              </div>
            </dl>
            <p className="text-xs text-faint">
              O caminho liga os pares que mais andam juntos: mostra por onde um choque tende a se espalhar, não prova que se
              espalhe. Quanto mais fraco o elo, menos passa.
            </p>
          </>
        )}
      </div>
    </section>
  );
}

const KINDS: (MacroEventKind | null)[] = [null, "copom", "oil", "dollar", "ore", "news"];

function significantOf(e: MacroEvent, net: MarketNetwork) {
  const shares = new Set(net.nodes.filter((n) => n.kind === "stock").map((n) => n.code));
  const measured = e.reactions.filter((r) => shares.has(r.code));
  return { measured: measured.length, significant: measured.filter((r) => r.significant).length };
}

function EventsList({
  net,
  events,
  active,
  onPick,
}: {
  net: MarketNetwork;
  events: MacroEvents;
  active: string | null;
  onPick: (id: string | null) => void;
}) {
  const [kind, setKind] = useState<MacroEventKind | null>(null);
  const shown = events.events.filter((e) => kind === null || e.kind === kind);
  return (
    <section className="card">
      <div className="card-head flex-wrap">
        <span className="label text-ink">Eventos macro do último ano</span>
        <span className="label">clique para pintar a rede</span>
      </div>
      <div className="flex flex-wrap gap-1.5 border-b border-line px-4 py-2.5" role="group" aria-label="Tipo de evento">
        {KINDS.map((k) => (
          <button
            key={k ?? "all"}
            type="button"
            aria-pressed={kind === k}
            onClick={() => setKind(k)}
            className={`border px-2 py-0.5 font-mono text-xs uppercase transition-colors duration-150 ${
              kind === k ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink"
            }`}
          >
            {k ? KIND_LABELS[k] : "Todos"}
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">Nenhum evento desse tipo no período.</p>
      ) : (
        <ul className="max-h-[26rem] divide-y divide-line overflow-y-auto">
          {shown.map((e) => {
            const { measured, significant } = significantOf(e, net);
            const index = e.reactions.find((r) => r.code === "BOVA11");
            const on = e.id === active;
            return (
              <li key={e.id}>
                <button
                  type="button"
                  aria-current={on || undefined}
                  onClick={() => onPick(on ? null : e.id)}
                  className={`grid w-full grid-cols-[1fr_auto] items-center gap-x-4 border-l-2 px-4 py-2.5 text-left transition-colors duration-150 ${
                    on ? "border-l-accent bg-surface" : "border-l-transparent hover:bg-surface"
                  }`}
                >
                  <span className="min-w-0">
                    <span className="label">
                      {KIND_LABELS[e.kind]} · <span className="num">{formatDate(e.day)}</span>
                    </span>
                    <span className="block truncate text-sm text-ink">{e.title}</span>
                  </span>
                  <span className="text-right">
                    <span className="num block text-sm font-semibold text-ink">
                      {significant}/{measured}
                    </span>
                    <span className="num block text-xs text-faint">
                      IBOV {index ? pct(index.car) : "—"}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <p className="border-t border-line px-4 py-2 text-xs text-faint">
        À direita: ações com reação significativa / medidas, e a reação do Ibovespa.
        {events.news_days === 0 && " As notícias do GDELT ainda não foram carregadas."}
      </p>
    </section>
  );
}

function EventPanel({
  event,
  net,
  code,
  all,
  onSelect,
  onClose,
}: {
  event: MacroEvent;
  net: MarketNetwork;
  code: string;
  all: MacroEvents;
  onSelect: (c: string) => void;
  onClose: () => void;
}) {
  const asked = event.reactions.find((r) => r.code === code);
  const shares = new Set(net.nodes.filter((n) => n.kind === "stock").map((n) => n.code));
  const moved = event.reactions
    .filter((r) => r.significant && shares.has(r.code))
    .sort((a, b) => a.car - b.car);
  const overlaps = all.events.filter((e) => event.overlaps.includes(e.id));
  const [first, last] = all.method.event_window;
  return (
    <section className="card enter" aria-live="polite">
      <div className="card-head flex-wrap">
        <span className="label text-ink">
          {KIND_LABELS[event.kind]} · <span className="num">{formatDate(event.day)}</span>
        </span>
        <button type="button" onClick={onClose} className="label link">
          fechar evento
        </button>
      </div>
      <div className="space-y-4 p-4">
        <p className="text-sm text-ink">{event.title}</p>
        <p className="text-xs text-muted">
          Reação somada nos pregões [{first}, +{last}] em torno do dia 0, o 1º pregão a partir de{" "}
          <span className="num">{formatDate(event.effective_on)}</span>
          {event.kind === "copom" && " (o comunicado sai depois do fechamento)"}.
        </p>
        {event.urls.length > 0 && (
          <ul className="space-y-1 text-xs">
            {event.urls.slice(0, 3).map((u) => (
              <li key={u} className="truncate">
                <a className="link text-muted" href={u} target="_blank" rel="noreferrer noopener">
                  {u.replace(/^https?:\/\/(www\.)?/, "")}
                </a>
              </li>
            ))}
          </ul>
        )}
        <dl className="grid grid-cols-2 gap-4">
          <div>
            <dt className="label">{nodeLabel(code)}</dt>
            <dd className="num mt-1 text-lg font-semibold text-ink">{asked ? pct(asked.car) : "—"}</dd>
            <dd className="num text-xs text-muted">
              {asked ? `z ${signed(asked.z)} · ${asked.significant ? "significativo" : "dentro do normal"}` : "sem histórico"}
            </dd>
          </div>
          <div>
            <dt className="label">Ações que reagiram</dt>
            <dd className="num mt-1 text-lg font-semibold text-ink">
              {moved.length} <span className="text-sm font-normal text-muted">de {[...shares].filter((c) => event.reactions.some((r) => r.code === c)).length}</span>
            </dd>
          </div>
        </dl>
        {asked && asked.flags.length > 0 && (
          <p className="border-l-2 border-l-warn bg-warn-soft px-3 py-2 text-sm text-ink">
            Atenção: {asked.flags.map((f) => FLAG_TEXT[f]).join("; ")}.
          </p>
        )}
        {overlaps.length > 0 && (
          <p className="border-l-2 border-l-warn bg-warn-soft px-3 py-2 text-sm text-ink">
            Atenção: outro evento na mesma janela ({overlaps.map((o) => `${KIND_LABELS[o.kind]} ${formatDate(o.day)}`).join(", ")}
            ); a reação mistura os dois.
          </p>
        )}
        {moved.length > 0 && (
          <div>
            <h3 className="label">Reações significativas</h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {moved.map((r) => (
                <button
                  key={r.code}
                  type="button"
                  onClick={() => onSelect(r.code)}
                  className="inline-flex items-center gap-1.5 border border-line px-2 py-0.5 font-mono text-xs text-ink hover:bg-surface"
                >
                  <span aria-hidden className="size-2 rounded-full" style={{ background: r.car < 0 ? "var(--viz-down)" : "var(--viz-up)" }} />
                  {nodeLabel(r.code)} <span className="num text-muted">{pct(r.car)}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function ReactionLegend() {
  const items: [string, string, boolean][] = [
    ["var(--viz-up)", "subiu além do normal", false],
    ["var(--viz-down)", "caiu além do normal", false],
    ["var(--faint)", "dentro do normal", false],
    ["transparent", "sem histórico", true],
  ];
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 border-t border-line px-4 py-3 text-xs text-muted">
      {items.map(([color, text, hollow]) => (
        <span key={text} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="size-2.5 rounded-full"
            style={{ background: color, border: hollow ? "1.5px solid var(--muted)" : undefined }}
          />
          {text}
        </span>
      ))}
    </div>
  );
}

export function NetworkPage() {
  const [params, setParams] = useSearchParams();
  const [community, setCommunity] = useState<number | null>(null);
  const query = useQuery({ queryKey: ["network"], queryFn: api.network, staleTime: 30 * 60_000 });
  const eventsQuery = useQuery({ queryKey: ["events"], queryFn: api.events, staleTime: 30 * 60_000 });
  const net = query.data;
  const asked = params.get("ativo")?.toUpperCase() ?? DEFAULT_ASSET;
  const selected = net ? (net.codes.includes(asked) ? asked : net.codes.includes(DEFAULT_ASSET) ? DEFAULT_ASSET : net.codes[0]) : null;
  const hub = net ? [...net.nodes].sort((a, b) => b.degree - a.degree)[0] : undefined;
  const askedFrom = params.get("de")?.toUpperCase() ?? null;
  const from = net && askedFrom && net.codes.includes(askedFrom) && askedFrom !== selected ? askedFrom : null;
  const path = net && from && selected ? treePath(net, from, selected) : null;
  const activeEvent = eventsQuery.data?.events.find((e) => e.id === params.get("evento")) ?? null;

  /** Changes some URL parameters, keeping the others. */
  const update = (changes: Record<string, string | null>) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of Object.entries(changes)) {
          if (v === null) next.delete(k);
          else next.set(k, v);
        }
        return next;
      },
      { replace: true, preventScrollReset: true },
    );

  const detail = useRef<HTMLDivElement>(null);
  const select = (code: string) => {
    setCommunity(null);
    update({ ativo: code });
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
          Quem anda com quem na bolsa: as ações mais negociadas, o Ibovespa, o petróleo, o dólar e o minério, ligados pelos pares que mais se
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
                <NetworkGraph
                  net={net!}
                  selected={selected}
                  community={community}
                  path={path}
                  reactions={activeEvent ? reactionsOf(activeEvent) : null}
                  onSelect={select}
                />
                {activeEvent && <ReactionLegend />}
                <Legend net={net!} />
              </section>
              {eventsQuery.isError ? (
                <ErrorMessage error={eventsQuery.error} />
              ) : eventsQuery.data ? (
                <EventsList
                  net={net!}
                  events={eventsQuery.data}
                  active={activeEvent?.id ?? null}
                  onPick={(id) => update({ evento: id })}
                />
              ) : (
                <Bone className="h-40" />
              )}
              <Communities
                net={net!}
                active={community}
                onToggle={(id) => setCommunity((c) => (c === id ? null : id))}
                onSelect={select}
              />
            </div>
            <div ref={detail} className="scroll-mt-20 space-y-6 lg:sticky lg:top-20">
              {activeEvent && selected && eventsQuery.data && (
                <EventPanel
                  event={activeEvent}
                  net={net!}
                  code={selected}
                  all={eventsQuery.data}
                  onSelect={select}
                  onClose={() => update({ evento: null })}
                />
              )}
              {selected && <AssetPanel net={net!} code={selected} onSelect={select} />}
              {selected && (
                <PathPanel net={net!} from={from} to={selected} onFrom={(c) => update({ de: c })} onSelect={select} />
              )}
              <Method net={net!} events={eventsQuery.data} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
