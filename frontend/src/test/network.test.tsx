import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { MacroEvents, MarketNetwork } from "../api/types";
import { AnswerText } from "../components/AnswerText";
import {
  communities,
  communityColor,
  nodeLabel,
  nodeName,
  ranked,
  rhoText,
  treeLinks,
  treePath,
} from "../lib/network";
import { NetworkPage } from "../pages/NetworkPage";

const codes = ["PETR4", "PRIO3", "BRENT", "BOVA11", "ITUB4", "BBDC4", "USDBRL", "VALE3"];
// Symmetric; PETR4 goes more with Brent than with the index, the dollar against the shares.
const R: Record<string, number> = {
  "PETR4-PRIO3": 0.62,
  "PETR4-BRENT": 0.46,
  "PETR4-BOVA11": 0.4,
  "PETR4-USDBRL": -0.12,
  "PRIO3-BRENT": 0.55,
  "BOVA11-ITUB4": 0.71,
  "BOVA11-BBDC4": 0.66,
  "ITUB4-BBDC4": 0.68,
  "BOVA11-USDBRL": -0.35,
  "VALE3-USDBRL": 0.2,
  "BOVA11-VALE3": 0.45,
};
const rho = codes.map((a) => codes.map((b) => (a === b ? 1 : (R[`${a}-${b}`] ?? R[`${b}-${a}`] ?? 0.1))));

const node = (code: string, community: number, degree: number, betweenness: number, x: number, y: number) => ({
  code,
  kind: (code === "BOVA11" ? "index" : code === "BRENT" || code === "USDBRL" ? "macro" : "stock") as "stock",
  covered: ["PETR4", "ITUB4", "VALE3"].includes(code),
  community,
  degree,
  betweenness,
  x,
  y,
  volume: null,
});

const network: MarketNetwork = {
  start: "2025-12-01",
  end: "2026-12-07",
  sessions: 252,
  modularity: 0.03,
  method: { window_sessions: 252, top_shares: 40, min_presence: 0.9, min_overlap: 200, max_daily_move: 0.2 },
  nodes: [
    node("BOVA11", 1, 4, 0.8, 0.5, 0.5),
    node("ITUB4", 1, 1, 0, 0.3, 0.2),
    node("BBDC4", 1, 1, 0, 0.7, 0.2),
    node("PETR4", 2, 3, 0.5, 0.5, 0.8),
    node("PRIO3", 2, 1, 0, 0.3, 0.95),
    node("BRENT", 2, 1, 0, 0.7, 0.95),
    node("USDBRL", 3, 2, 0.2, 0.9, 0.5),
    node("VALE3", 0, 1, 0, 1, 0.7),
  ],
  edges: [
    { a: "BOVA11", b: "ITUB4", rho: 0.71 },
    { a: "BOVA11", b: "BBDC4", rho: 0.66 },
    { a: "BOVA11", b: "PETR4", rho: 0.4 },
    { a: "PETR4", b: "PRIO3", rho: 0.62 },
    { a: "PETR4", b: "BRENT", rho: 0.46 },
    { a: "BOVA11", b: "USDBRL", rho: -0.35 },
    { a: "USDBRL", b: "VALE3", rho: 0.2 },
  ],
  codes,
  rho,
};

afterEach(() => vi.unstubAllGlobals());

const reaction = (code: string, car: number, significant: boolean) => ({
  code,
  car,
  z: significant ? Math.sign(car) * 3 : 0.4,
  significant,
  flags: [],
});

const events: MacroEvents = {
  start: "2025-12-01",
  end: "2026-12-07",
  news_days: 0,
  method: {
    model: "constant mean",
    event_window: [-1, 1],
    estimation_sessions: 120,
    estimation_gap: 10,
    significance_z: 2,
    shock_sigmas: 3,
    shock_lookback: 120,
    news_sigmas: 3,
    news_lookback: 60,
  },
  events: [
    {
      id: "copom-282",
      kind: "copom",
      day: "2026-11-04",
      effective_on: "2026-11-05",
      title: "Copom (282ª reunião): Copom mantém a taxa Selic em 13,75% a.a.",
      size: null,
      urls: [],
      overlaps: [],
      reactions: [reaction("ITUB4", 0.004, false), reaction("BOVA11", 0.002, false)],
    },
    {
      id: "oil-2026-03-09",
      kind: "oil",
      day: "2026-03-09",
      effective_on: "2026-03-09",
      title: "Petróleo Brent −9,8% no dia",
      size: -0.098,
      urls: [],
      overlaps: [],
      reactions: [
        reaction("PETR4", -0.071, true),
        reaction("PRIO3", -0.093, true),
        reaction("ITUB4", -0.004, false),
        reaction("BOVA11", -0.012, false),
      ],
    },
  ],
};

function stubNetwork(body: unknown = network, status = 200) {
  const fetch = vi.fn(async (url: string) =>
    url === "/api/events"
      ? new Response(JSON.stringify(events), { headers: { "Content-Type": "application/json" } })
      : new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

function Where() {
  const location = useLocation();
  return <output data-testid="where">{location.pathname + location.search}</output>;
}

function renderAt(url: string, ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="*" element={<>{ui}<Where /></>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("network helpers", () => {
  it("names the macro series, iron ore included", () => {
    expect(nodeLabel("IRONORE")).toBe("MINÉRIO");
    expect(nodeName("IRONORE")).toBe("Minério de ferro");
    expect(nodeLabel("USDBRL")).toBe("DÓLAR");
    expect(nodeLabel("PETR4")).toBe("PETR4");
  });

  it("formats correlations signed, with Portuguese decimals", () => {
    expect(rhoText(0.456)).toBe("+0,46");
    expect(rhoText(-0.12)).toBe("−0,12");
    expect(rhoText(null)).toBe("—");
  });

  it("ranks peers, lists tree links and groups communities with the loners last", () => {
    expect(ranked(network, "PETR4").slice(0, 2)).toEqual([
      { code: "PRIO3", rho: 0.62 },
      { code: "BRENT", rho: 0.46 },
    ]);
    expect(treeLinks(network, "PETR4").sort()).toEqual(["BOVA11", "BRENT", "PRIO3"]);
    expect(communities(network).map((g) => g.id)).toEqual([1, 2, 3, 0]);
  });

  it("colors only the three largest communities", () => {
    expect(communityColor(1)).toBe("var(--cat-1)");
    expect(communityColor(3)).toBe("var(--cat-3)");
    expect(communityColor(4)).toBe("var(--faint)");
    expect(communityColor(0)).toBe("transparent");
  });
});

describe("Rede page", () => {
  it("answers whether PETR4 goes more with Brent or with the Ibovespa", async () => {
    const fetch = stubNetwork();
    renderAt("/rede", <NetworkPage />);

    expect(await screen.findByText("Rede do mercado")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith("/api/network", undefined);
    expect(await screen.findByText(/PETR4 anda mais com o Brent/)).toHaveTextContent(
      "PETR4 anda mais com o Brent (+0,46) do que com o Ibovespa (+0,40).",
    );
    expect(screen.getByText("Centro da árvore").nextSibling).toHaveTextContent("IBOV");
    expect(screen.getByRole("group", { name: /Árvore geradora mínima de 8 ativos/ })).toBeInTheDocument();
  });

  it("clicking a node selects it and keeps it in the URL", async () => {
    stubNetwork();
    renderAt("/rede", <NetworkPage />);
    const graph = await screen.findByRole("group", { name: /Árvore geradora mínima/ });

    await userEvent.click(within(graph).getByRole("button", { name: /^ITUB4/ }));

    expect(screen.getByTestId("where")).toHaveTextContent("ativo=ITUB4");
    expect(screen.getByText(/ITUB4 anda mais com o Ibovespa/)).toBeInTheDocument();
  });

  it("explains a weak grouping and lists the tree links as a table", async () => {
    stubNetwork();
    renderAt("/rede?ativo=VALE3", <NetworkPage />);
    expect(await screen.findByText(/Aqui ela é baixa/)).toBeInTheDocument();
    const table = screen.getByRole("table", { hidden: true });
    expect(within(table).getAllByRole("row", { hidden: true })).toHaveLength(8); // header + 7 edges
    expect(screen.getByText(/VALE3 anda mais com/)).toHaveTextContent("VALE3 anda mais com o Ibovespa (+0,45) do que com o dólar (+0,20).");
  });

  it("says when there is not a year of prices yet", async () => {
    stubNetwork({ detail: "sem um ano de preços para montar a rede" }, 404);
    renderAt("/rede", <NetworkPage />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("contagion path", () => {
  it("walks the tree from Brent to a bank through the index", () => {
    expect(treePath(network, "BRENT", "ITUB4")).toEqual(["BRENT", "PETR4", "BOVA11", "ITUB4"]);
    expect(treePath(network, "ITUB4", "ITUB4")).toBeNull();
  });

  it("highlights the path and names its weakest link", async () => {
    stubNetwork();
    renderAt("/rede?ativo=ITUB4", <NetworkPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Brent" }));

    expect(screen.getByTestId("where")).toHaveTextContent("de=BRENT");
    const chain = screen.getByRole("list", { name: "Caminho" });
    expect(within(chain).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "BRENT",
      "→+0,46→PETR4",
      "→+0,40→IBOV",
      "→+0,71→ITUB4",
    ]);
    expect(screen.getByText("Elo mais fraco").nextSibling).toHaveTextContent("PETR4–IBOV +0,40");
    const graph = screen.getByRole("group", { name: /Árvore geradora mínima/ });
    expect(graph.querySelectorAll("line[data-path]")).toHaveLength(3);
  });
});

describe("macro events on the network", () => {
  it("lists the events and paints the graph by the chosen one", async () => {
    stubNetwork();
    renderAt("/rede?ativo=PRIO3", <NetworkPage />);

    const oil = await screen.findByRole("button", { name: /Petróleo Brent −9,8% no dia/ });
    expect(oil).toHaveTextContent("2/3"); // PETR4 and PRIO3 of the 3 measured shares
    await userEvent.click(oil);

    expect(screen.getByTestId("where")).toHaveTextContent("evento=oil-2026-03-09");
    expect(screen.getByText("caiu além do normal")).toBeInTheDocument();
    const graph = screen.getByRole("group", { name: /Árvore geradora mínima/ });
    expect(within(graph).getByRole("button", { name: /^PRIO3, reação −9,30%/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /PRIO3 −9,30%/ })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "fechar evento" }));
    expect(screen.getByTestId("where")).not.toHaveTextContent("evento=");
  });

  it("filters by kind", async () => {
    stubNetwork();
    renderAt("/rede", <NetworkPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Copom" }));
    expect(screen.queryByRole("button", { name: /Petróleo Brent/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copom mantém/ })).toBeInTheDocument();
  });
});

describe("agent network citation", () => {
  it("shows the correlations and links to the network", async () => {
    const { AgentCitations } = await import("../components/Citations");
    renderAt(
      "/perguntas",
      <ul>
        <AgentCitations
          citations={[
            {
              id: "R1",
              kind: "network",
              data: {
                code: "PETR4",
                start: "2025-12-01",
                end: "2026-12-07",
                correlations: [
                  { code: "BRENT", label: "Brent", rho: 0.46 },
                  { code: "BOVA11", label: "Ibovespa (BOVA11)", rho: 0.4 },
                ],
              },
            },
          ]}
        />
      </ul>,
    );
    expect(screen.getByText("PETR4 · rede do mercado")).toBeInTheDocument();
    expect(screen.getByText("+0,46")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver na rede" })).toHaveAttribute("href", "/rede?ativo=PETR4");
  });

  it("shows a contagion path and a macro event", async () => {
    const { AgentCitations } = await import("../components/Citations");
    renderAt(
      "/perguntas",
      <ul>
        <AgentCitations
          citations={[
            {
              id: "R1",
              kind: "path",
              data: {
                source: "BRENT",
                target: "ITUB4",
                path: ["BRENT", "PETR4", "BOVA11", "ITUB4"],
                hops: [
                  { a: "BRENT", b: "PETR4", rho: 0.46 },
                  { a: "PETR4", b: "BOVA11", rho: 0.4 },
                  { a: "BOVA11", b: "ITUB4", rho: 0.71 },
                ],
                direct_rho: 0.1,
              },
            },
            {
              id: "E1",
              kind: "macro",
              data: {
                id: "oil-2026-03-09",
                kind: "oil",
                title: "Petróleo Brent −9,8% no dia",
                day: "2026-03-09",
                asset: "PRIO3",
                reaction: { car: -0.093, z: -3.1, significant: true },
                index: { car: -0.012, z: -0.5, significant: false },
              },
            },
          ]}
        />
      </ul>,
    );
    expect(screen.getByText("BRENT → ITUB4 · caminho de contágio")).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: "Ver na rede" });
    expect(links[0]).toHaveAttribute("href", "/rede?ativo=ITUB4&de=BRENT");
    expect(screen.getByText("−9,30%")).toBeInTheDocument();
    expect(links[1]).toHaveAttribute("href", "/rede?evento=oil-2026-03-09&ativo=PRIO3");
  });

  it("turns the R, I and E markers into buttons", () => {
    render(<AnswerText text="Anda com o Brent [R1], caiu [I1] e [E1]." ids={new Set(["R1", "I1", "E1"])} />);
    expect(screen.getByRole("button", { name: "Ver fonte E1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver fonte R1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver fonte I1" })).toBeInTheDocument();
  });
});
