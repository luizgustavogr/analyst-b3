import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { MarketNetwork } from "../api/types";
import { AnswerText } from "../components/AnswerText";
import { communities, communityColor, ranked, rhoText, treeLinks } from "../lib/network";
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

function stubNetwork(body: unknown = network, status = 200) {
  const fetch = vi.fn(
    async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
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

  it("turns the R and I markers into buttons", () => {
    render(<AnswerText text="Anda com o Brent [R1] e caiu [I1]." ids={new Set(["R1", "I1"])} />);
    expect(screen.getByRole("button", { name: "Ver fonte R1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver fonte I1" })).toBeInTheDocument();
  });
});
