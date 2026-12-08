import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CompanyImpact } from "../api/types";
import { PassageCard } from "../components/Citations";
import { pct, quoteTicker, signed } from "../lib/impact";
import { ImpactPage } from "../pages/ImpactPage";

const path = Array.from({ length: 16 }, (_, i) => ({
  offset: i - 5,
  session: `2026-03-${String(20 + i).padStart(2, "0")}`,
  abnormal_return: i === 5 ? -0.05 : 0.002,
}));

const impact: CompanyImpact = {
  ticker: "PETR4",
  name: "PETROBRAS",
  benchmark: "BOVA11",
  prices_through: "2026-12-04",
  payouts_adjusted: true,
  method: {
    model: "market model",
    event_window: [-1, 1],
    path_window: [-5, 10],
    estimation_sessions: 120,
    estimation_gap: 10,
    significance_z: 2,
  },
  events: [
    {
      delivered_on: "2026-03-31",
      documents: [{ id: 7, doc_type: "Fato Relevante", title: "Presidente do Conselho" }],
      study: {
        day_zero: "2026-03-31",
        car: -0.0681,
        z: -2.93,
        significant: true,
        window_sessions: 3,
        beta: 0.55,
        sigma: 0.013,
        estimation_sessions: 120,
        flags: [],
        path,
      },
    },
    {
      delivered_on: "2026-03-12",
      documents: [{ id: 8, doc_type: "Press-release", title: "Resultado 4T25" }],
      study: {
        day_zero: "2026-03-12",
        car: 0.012,
        z: 0.6,
        significant: false,
        window_sessions: 3,
        beta: 0.6,
        sigma: 0.013,
        estimation_sessions: 120,
        flags: ["overlapping_event"],
        path,
      },
    },
    { delivered_on: "2025-01-29", documents: [{ id: 9, doc_type: "Fato Relevante", title: "Antigo" }], study: null },
  ],
};

afterEach(() => vi.unstubAllGlobals());

function stubImpact() {
  const fetch = vi.fn(async () => new Response(JSON.stringify(impact), { headers: { "Content-Type": "application/json" } }));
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

describe("impact formatting", () => {
  it("signs percentages and z with Portuguese decimals", () => {
    expect(pct(-0.0681)).toBe("−6,81%");
    expect(pct(0.012, 1)).toBe("+1,2%");
    expect(signed(2.934)).toBe("+2,93");
  });
  it("measures the most traded class of the cited company", () => {
    expect(quoteTicker("PETR3")).toBe("PETR4");
    expect(quoteTicker("ITUB3")).toBe("ITUB4");
    expect(quoteTicker("MGLU3")).toBeNull();
  });
});

describe("Impacto page", () => {
  it("opens the latest measured event, with its numbers and chart", async () => {
    const fetch = stubImpact();
    renderAt("/impacto", <ImpactPage />);

    expect(await screen.findByText("Impacto dos fatos relevantes")).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith("/api/impact/PETR4", undefined);
    expect(await screen.findByText("−6,81%", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByText("−2,93", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Retorno anormal diário/ })).toBeInTheDocument();
    // 2 measured (the third has no history), 1 significant.
    expect(screen.getByText("Eventos medidos").nextSibling).toHaveTextContent("2");
    expect(screen.getByText("Significativos").nextSibling).toHaveTextContent("1");
  });

  it("picking an event shows its warnings and keeps it in the URL", async () => {
    stubImpact();
    renderAt("/impacto?empresa=PETR4", <ImpactPage />);

    await userEvent.click(await screen.findByRole("button", { name: /Resultado 4T25/ }));

    expect(screen.getByTestId("where")).toHaveTextContent("evento=2026-03-12");
    expect(screen.getByText(/Outro documento da empresa saiu a um pregão/)).toBeInTheDocument();
    expect(screen.getByText("dentro do normal")).toBeInTheDocument();
  });

  it("the chart has a table view", async () => {
    stubImpact();
    renderAt("/impacto?evento=2026-03-31", <ImpactPage />);
    const table = await screen.findByRole("table", { hidden: true });
    expect(within(table).getAllByRole("row", { hidden: true })).toHaveLength(17); // header + 16 sessions
  });

  it("switching company asks for its events", async () => {
    const fetch = stubImpact();
    renderAt("/impacto", <ImpactPage />);
    await userEvent.click(await screen.findByRole("button", { name: /VALE3/ }));
    expect(fetch).toHaveBeenCalledWith("/api/impact/VALE3", undefined);
    expect(screen.getByTestId("where")).toHaveTextContent("empresa=VALE3");
  });
});

describe("impact badge on a cited filing", () => {
  const passage = {
    id: "P1",
    document_id: 7,
    source_id: "1",
    ticker: "PETR3",
    doc_type: "Fato Relevante",
    title: "Presidente do Conselho",
    reference_date: "2026-03-31",
    pages: "1",
    source_url: "https://www.rad.cvm.gov.br/doc/1",
  };

  it("shows the reaction and links to the event", async () => {
    stubImpact();
    renderAt("/perguntas", <PassageCard p={passage} />);
    const badge = await screen.findByRole("link", { name: /Reação −6,8% · z −2,9 · significativa/ });
    expect(badge).toHaveAttribute("href", "/impacto?empresa=PETR4&evento=2026-03-31");
  });

  it("asks nothing for a filing type that is not measured", () => {
    const fetch = stubImpact();
    renderAt("/perguntas", <PassageCard p={{ ...passage, doc_type: "Apresentações a analistas/agentes do mercado" }} />);
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("agent impact citation", () => {
  it("shows the reaction, its warnings and a link to the chart", async () => {
    const { AgentCitations } = await import("../components/Citations");
    renderAt(
      "/perguntas",
      <ul>
        <AgentCitations
          citations={[
            {
              id: "I1",
              kind: "impact",
              data: {
                ticker: "WEGE3",
                delivered_on: "2025-07-23",
                documents: [{ id: 3, doc_type: "Press-release", title: "Release de Resultados 2T25" }],
                car: -0.1323,
                z: -3.83,
                significant: true,
                flags: ["payouts_incomplete"],
              },
            },
          ]}
        />
      </ul>,
    );
    expect(screen.getByText("−13,23%")).toBeInTheDocument();
    expect(screen.getByText("significativo")).toBeInTheDocument();
    expect(screen.getByText(/Atenção: proventos incompletos/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver o gráfico" })).toHaveAttribute(
      "href",
      "/impacto?empresa=WEGE3&evento=2025-07-23",
    );
  });
});
