import { useState } from "react";
import type { EventReaction, MarketNetwork, NetworkNode } from "../api/types";
import { pct, signed } from "../lib/impact";
import { communityColor, nodeLabel, nodeName, rhoOf, rhoText } from "../lib/network";
import { useWidth } from "../lib/useWidth";
import { pick } from "../i18n";
import { network } from "../i18n/network";

const PAD = { x: 34, y: 22 };

/** What a node is painted by: its community, or its reaction to a macro event. */
function fillOf(n: NetworkNode, reactions: Record<string, EventReaction> | null): [string, boolean] {
  if (!reactions) return [communityColor(n.community), n.community === 0];
  const r = reactions[n.code];
  if (!r) return ["transparent", true]; // not enough history to measure
  if (!r.significant) return ["var(--faint)", false];
  return [r.car < 0 ? "var(--viz-down)" : "var(--viz-up)", false];
}

/** Square for the index, diamond for oil, the dollar and iron ore, circle for shares. */
function Mark({ n, r, fill, hollow }: { n: NetworkNode; r: number; fill: string; hollow: boolean }) {
  const common = {
    fill,
    stroke: hollow ? "var(--muted)" : "var(--panel)",
    strokeWidth: hollow ? 1.5 : 2,
  };
  if (n.kind === "index") return <rect x={-r} y={-r} width={2 * r} height={2 * r} rx={2} {...common} />;
  if (n.kind === "macro") {
    const d = r * 1.3;
    return <path d={`M0,${-d} L${d},0 L0,${d} L${-d},0 Z`} {...common} />;
  }
  return <circle r={r} {...common} />;
}

/**
 * The minimum spanning tree drawn from the server's layout: each asset hangs on
 * the one it moves most with. Thicker lines are stronger correlations, bigger
 * marks lie on more paths between the others (betweenness).
 *
 * `path` lights a contagion path; `reactions` paints each asset by how it
 * reacted to a macro event instead of by its community.
 */
export function NetworkGraph({
  net,
  selected,
  community,
  path = null,
  reactions = null,
  onSelect,
}: {
  net: MarketNetwork;
  selected: string | null;
  community: number | null;
  path?: string[] | null;
  reactions?: Record<string, EventReaction> | null;
  onSelect: (code: string) => void;
}) {
  const t = pick(network).graph;
  const [hover, setHover] = useState<string | null>(null);
  const [box, W] = useWidth<HTMLDivElement>();
  const H = Math.round(Math.max(380, Math.min(600, W * 0.7)));
  const px = (x: number) => PAD.x + x * (W - 2 * PAD.x);
  const py = (y: number) => PAD.y + y * (H - 2 * PAD.y);
  const at = new Map(net.nodes.map((n) => [n.code, n]));
  const maxB = Math.max(...net.nodes.map((n) => n.betweenness), 1e-9);
  const radius = (n: NetworkNode) => 4.5 + 8 * Math.sqrt(n.betweenness / maxB);

  const onPath = new Set(path ?? []);
  const pathEdge = (a: string, b: string) => {
    if (!path) return false;
    const i = path.indexOf(a);
    return i >= 0 && (path[i + 1] === b || path[i - 1] === b);
  };

  // The selected (or hovered) asset's tree links are drawn dark. Hovering, a
  // highlighted community or a path fades the rest; otherwise the whole tree stays readable.
  const focus = hover ?? selected;
  const neighbors = new Set(
    hover ? net.edges.filter((e) => e.a === hover || e.b === hover).flatMap((e) => [e.a, e.b]) : [],
  );
  const lit = (code: string) => {
    if (hover !== null) return neighbors.has(code);
    if (community !== null) return at.get(code)?.community === community;
    // Painted by an event, every asset must stay visible; the path keeps its color.
    if (path && !reactions) return onPath.has(code);
    return true;
  };

  const shown = hover ? at.get(hover) : undefined;
  const pairWith = selected && hover && hover !== selected ? rhoOf(net, selected, hover) : null;
  const shownReaction = shown && reactions ? reactions[shown.code] : undefined;

  return (
    <div className="relative" ref={box}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="block h-auto w-full touch-manipulation"
        role="group"
        aria-label={t.label(net.nodes.length)}
        onMouseLeave={() => setHover(null)}
      >
        {net.edges.map((e) => {
          const a = at.get(e.a)!;
          const b = at.get(e.b)!;
          const on = lit(e.a) && lit(e.b);
          const traced = pathEdge(e.a, e.b);
          const strong = !path && focus !== null && community === null && (e.a === focus || e.b === focus);
          return (
            <line
              key={`${e.a}-${e.b}`}
              x1={px(a.x)}
              y1={py(a.y)}
              x2={px(b.x)}
              y2={py(b.y)}
              stroke={traced ? "var(--accent)" : strong ? "var(--ink)" : "var(--line-strong)"}
              strokeWidth={(traced ? 2 : 1) + 3 * Math.max(e.rho, 0)}
              strokeLinecap="round"
              opacity={on || traced ? 1 : 0.25}
              data-path={traced || undefined}
              className="transition-opacity duration-150"
            />
          );
        })}

        {net.nodes.map((n) => {
          const r = radius(n);
          const on = lit(n.code);
          const isSel = n.code === selected;
          const label = nodeLabel(n.code);
          const right = px(n.x) < W - 70;
          const [fill, hollow] = fillOf(n, reactions);
          const reaction = reactions?.[n.code];
          return (
            <g
              key={n.code}
              transform={`translate(${px(n.x)},${py(n.y)})`}
              opacity={on ? 1 : 0.3}
              className="cursor-pointer outline-none transition-opacity duration-150"
              tabIndex={0}
              role="button"
              aria-pressed={isSel}
              aria-label={`${n.code}${nodeName(n.code) ? `, ${nodeName(n.code)}` : ""}${
                reaction ? `, ${t.reaction} ${pct(reaction.car)}` : ""
              }`}
              onMouseEnter={() => setHover(n.code)}
              onFocus={() => setHover(n.code)}
              onBlur={() => setHover(null)}
              onClick={() => onSelect(n.code)}
              onKeyDown={(ev) => {
                if (ev.key === "Enter" || ev.key === " ") {
                  ev.preventDefault();
                  onSelect(n.code);
                }
              }}
            >
              {/* The hit target is bigger than the mark. */}
              <circle r={Math.max(r + 6, 12)} fill="transparent" />
              {(isSel || n.covered) && (
                <circle
                  r={r + (n.kind === "macro" ? 6 : 4)}
                  fill="none"
                  stroke={isSel ? "var(--accent)" : "var(--ink)"}
                  strokeWidth={isSel ? 2 : 1.25}
                />
              )}
              <Mark n={n} r={r} fill={fill} hollow={hollow} />
              <text
                x={right ? r + 5 : -(r + 5)}
                y={3.5}
                textAnchor={right ? "start" : "end"}
                className={`pointer-events-none font-mono text-[10.5px] ${
                  isSel || n.covered || n.kind !== "stock" || onPath.has(n.code)
                    ? "fill-[var(--ink)] font-semibold"
                    : "fill-[var(--muted)]"
                }`}
                style={{ paintOrder: "stroke", stroke: "var(--panel)", strokeWidth: 3, strokeLinejoin: "round" }}
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>

      {shown && (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 border border-line-strong bg-panel px-2.5 py-1.5 text-xs shadow-lg"
          style={{
            left: `${Math.min(85, Math.max(15, (px(shown.x) / W) * 100))}%`,
            top: py(shown.y) + radius(shown) + 10,
          }}
          role="status"
        >
          <div className="label text-ink">
            {shown.code}
            {nodeName(shown.code) && <span className="text-muted normal-case"> · {nodeName(shown.code)}</span>}
          </div>
          {reactions ? (
            <div className="num mt-0.5 text-muted">
              {shownReaction ? (
                <>
                  {t.reaction} <span className="font-semibold text-ink">{pct(shownReaction.car)}</span> · z{" "}
                  {signed(shownReaction.z)}
                </>
              ) : (
                t.noHistory
              )}
            </div>
          ) : pairWith !== null ? (
            <div className="num mt-0.5 text-muted">
              {t.rhoWith} {nodeLabel(selected!)} <span className="font-semibold text-ink">{rhoText(pairWith)}</span>
            </div>
          ) : shown.code === "BOVA11" ? (
            <div className="num mt-0.5 text-muted">
              <span className="font-semibold text-ink">{shown.degree}</span> {t.treeLinks}
            </div>
          ) : (
            <div className="num mt-0.5 text-muted">
              {t.rhoWith} Ibovespa <span className="font-semibold text-ink">{rhoText(rhoOf(net, shown.code, "BOVA11"))}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
