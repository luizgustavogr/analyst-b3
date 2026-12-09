import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import type { AgentResult, AskResult } from "../api/types";
import { AskAnswer } from "../components/AskAnswer";
import { PassageCard } from "../components/Citations";
import { errorText } from "../lib/errors";
import { cvmUrl } from "../lib/urls";
import { AskPage } from "../pages/AskPage";
import { AskSessionProvider } from "../components/AskSessionProvider";

const askResult: AskResult = {
  question: "Lucro da Petrobras no 4T25?",
  answer: "O lucro líquido foi de R$ 10 bilhões [F1], conforme o release [P1].",
  found: true,
  grounded: true,
  facts: [
    { id: "F1", metric: "Lucro líquido", value: "R$ 10,0 bi", period: "4T25", source: "DFP 2025", derived: true },
  ],
  passages: [
    {
      id: "P1",
      document_id: 7,
      source_id: "1234",
      ticker: "PETR4",
      doc_type: "fato_relevante",
      title: "Resultado 4T25",
      reference_date: "2026-02-20",
      pages: "6-7",
      source_url: "https://www.rad.cvm.gov.br/doc/1234",
    },
  ],
  interpretation: { ticker: "PETR4", period: "4T25", metrics: ["net_income"], tickers: ["PETR4"] },
  model: "gemini",
  input_tokens: 1,
  output_tokens: 1,
  elapsed_ms: 900,
};

afterEach(() => vi.unstubAllGlobals());

function renderWithClient(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AskSessionProvider>{ui}</AskSessionProvider>
    </QueryClientProvider>,
  );
}

describe("errorText", () => {
  it("explains a 429 with the wait time", () => {
    expect(errorText(new ApiError(429, "x", 150))).toBe(
      "Limite de perguntas atingido. Tente de novo em 3 min.",
    );
  });
  it("gives long waits (the daily limits) in hours", () => {
    expect(errorText(new ApiError(429, "x", 5 * 3600 + 10))).toBe(
      "Limite de perguntas atingido. Tente de novo em 6 h.",
    );
  });
  it("handles nginx's burst 429, which has no Retry-After", () => {
    expect(errorText(new ApiError(429, "Too Many Requests"))).toBe(
      "Limite de perguntas atingido. Tente de novo em instantes.",
    );
  });
  it("falls back when the API is unreachable", () => {
    expect(errorText(new TypeError("fetch failed"))).toBe("Não foi possível falar com a API.");
  });
});

describe("AskAnswer", () => {
  it("links each passage to our PDF at the cited page and to the CVM original", () => {
    renderWithClient(<AskAnswer result={askResult} />);
    expect(screen.getByText(/R\$ 10 bilhões/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Abrir na p\. 6/ })).toHaveAttribute(
      "href",
      "/api/documents/7/pdf#page=6",
    );
    expect(screen.getByRole("link", { name: /Original na CVM/ })).toHaveAttribute(
      "href",
      "https://www.rad.cvm.gov.br/doc/1234",
    );
    expect(screen.getByText("calculado")).toBeInTheDocument();
  });
});

describe("AskPage agent mode", () => {
  it("shows the streamed steps and then the answer", async () => {
    const result: AgentResult = {
      question: "P/L da Petrobras?",
      answer: "O P/L é 4,2 [M1].",
      found: true,
      grounded: true,
      citations: [],
      tool_calls: [],
      llm_calls: 2,
      llm_ms: [500, 400],
      input_tokens: 1,
      output_tokens: 1,
      model: "gemini",
      elapsed_ms: 1800,
      disclaimers: ["Cotações com atraso."],
    };
    const sse =
      'event: step\ndata: {"type":"step","tool":"dados_mercado","args":{"ticker":"PETR4"}}\n\n' +
      'event: answering\ndata: {"type":"answering"}\n\n' +
      `event: answer\ndata: ${JSON.stringify(result)}\n\n`;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith("/agent/stream") ? new Response(sse) : Response.json({}, { status: 404 }),
        ),
      ),
    );

    renderWithClient(<AskPage />);
    await userEvent.click(screen.getByRole("radio", { name: "Agente" }));
    await userEvent.type(screen.getByLabelText("Pergunta"), "P/L da Petrobras?");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByText(/O P\/L é 4,2/)).toBeInTheDocument();
    expect(screen.getByText("Escrevendo a resposta")).toBeInTheDocument();
    expect(screen.getByText("Cotações com atraso.")).toBeInTheDocument();
  });
});

describe("OpsPage", () => {
  it("shows documents left alone on purpose in their own columns", async () => {
    const { OpsPage } = await import("../pages/OpsPage");
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith("/usage")
            ? Response.json({ calls_today: 400, daily_limit: 450, calls_last_minute: 0, minute_limit: 14, resets_at: "2026-12-04T08:00:00Z" })
            : url.endsWith("/sources")
            ? Response.json({ checked_on: "2026-12-09", sources: [] })
            : url.endsWith("/documents/summary")
            ? Response.json([
                { doc_type: "Press-release", status: "embedded", count: 32 },
                { doc_type: "Press-release", status: "superseded", count: 8 },
                { doc_type: "Apresentações", status: "archived", count: 100 },
              ])
            : Response.json([
                {
                  id: "1",
                  job_type: "collect",
                  status: "succeeded",
                  payload: { years: [2026], result: { downloads_queued: 3 } },
                  attempts: 1,
                  error: null,
                  created_at: "2026-12-03T12:00:00Z",
                  started_at: null,
                  finished_at: null,
                },
              ]),
        ),
      ),
    );

    renderWithClient(<OpsPage />);

    const archived = await screen.findByRole("row", { name: /Apresentações/ });
    expect(archived).toHaveTextContent("100");
    expect(screen.getByRole("columnheader", { name: "Só arquivado" })).toHaveAttribute(
      "title",
      expect.stringContaining("não processado"),
    );
    expect(screen.getByRole("row", { name: /Press-release/ })).toHaveTextContent("8");
    expect(await screen.findByText("downloads: 3")).toBeInTheDocument();
  });

  it("flags a late collection with an icon and a label, not color alone", async () => {
    const { OpsPage } = await import("../pages/OpsPage");
    const source = (id: string, name: string, latest: string | null, age: number | null, status: string) => ({
      id,
      name,
      provider: "fonte",
      task: "preços, 07:30",
      latest,
      age_days: age,
      max_age_days: 5,
      status,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith("/sources")
            ? Response.json({
                checked_on: "2026-12-09",
                sources: [
                  source("closes", "Cotações", "2026-12-08", 1, "ok"),
                  source("ore", "Minério de ferro", "2026-11-20", 19, "late"),
                  source("payouts", "Proventos", null, null, "empty"),
                ],
              })
            : Response.json([]),
        ),
      ),
    );

    renderWithClient(<OpsPage />);

    await screen.findByText("Minério de ferro");
    const rows = within(screen.getByRole("list", { name: "Fontes" })).getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringMatching(/Cotações.*08\/12\/2026.*ontem.*Em dia/),
      expect.stringMatching(/Minério de ferro.*20\/11\/2026.*há 19 dias.*Atrasada/),
      expect.stringMatching(/Proventos.*nenhum dado.*Sem dados/),
    ]);
    expect(screen.getByText(/2 fontes precisam de atenção/)).toBeInTheDocument();
  });
});

describe("citations in the answer", () => {
  it("turn known markers into buttons that jump to and flash their source", async () => {
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    renderWithClient(<AskAnswer result={{ ...askResult, answer: "Lucro de R$ 10 bi [F1], visto em [P1] e [X9]." }} />);

    await userEvent.click(screen.getByRole("button", { name: "Ver fonte P1" }));

    const source = document.getElementById("cite-P1")!;
    expect(scrolled).toHaveBeenCalledTimes(1);
    expect(source).toHaveClass("cited");
    expect(source).toHaveFocus();
    // A marker with no source behind it stays plain text, not a dead button.
    expect(screen.queryByRole("button", { name: "Ver fonte X9" })).toBeNull();
    expect(screen.getByText(/\[X9\]/)).toBeInTheDocument();
  });
});

describe("buildTimeline", () => {
  it("measures each step from the moment its events arrived", async () => {
    const { buildTimeline } = await import("../lib/timeline");
    const items = buildTimeline(
      0,
      [
        { type: "step", tool: "metricas_cvm", args: { empresa: "WEG" }, at: 1200 },
        { type: "step", tool: "calculadora", args: { expressao: "1/2" }, at: 1250 },
        { type: "tool_result", tool: "calculadora", summary: "0.5", at: 1300 },
        { type: "tool_result", tool: "metricas_cvm", summary: "[F1] ...", at: 1900 },
        { type: "answering", at: 2600 },
      ],
      4100,
    );

    expect(items.map((i) => [i.label, i.end! - i.start])).toEqual([
      ["Lendo a pergunta", 1200],
      ["Consultando números da CVM", 700],
      ["Calculando", 50],
      ["Escrevendo a resposta", 700], // from the last tool result to "answering"
    ]);
    expect(items[1].summary).toBe("[F1] ...");
  });

  it("leaves the current step open while the agent works", async () => {
    const { buildTimeline } = await import("../lib/timeline");
    const items = buildTimeline(0, [{ type: "step", tool: "dados_mercado", args: {}, at: 900 }], null);
    expect(items.at(-1)?.end).toBeUndefined();
  });
});

describe("buildTimeline, second round of tools", () => {
  it("shows the model reading results between rounds", async () => {
    const { buildTimeline } = await import("../lib/timeline");
    const items = buildTimeline(
      0,
      [
        { type: "step", tool: "metricas_cvm", args: {}, at: 1000 },
        { type: "tool_result", tool: "metricas_cvm", summary: "", at: 1500 },
        { type: "step", tool: "calculadora", args: {}, at: 3500 },
        { type: "tool_result", tool: "calculadora", summary: "", at: 3510 },
      ],
      null,
    );
    expect(items.map((i) => [i.label, i.end === undefined ? "aberto" : i.end - i.start])).toEqual([
      ["Lendo a pergunta", 1000],
      ["Consultando números da CVM", 500],
      ["Analisando os resultados", 2000],
      ["Calculando", 10],
      ["Analisando os resultados", "aberto"],
    ]);
  });
});

describe("ops panel figures", () => {
  it("folds the statuses into four groups, largest type first", async () => {
    const { splitByType } = await import("../lib/pipeline");
    const { types, totals } = splitByType([
      { doc_type: "Fato Relevante", status: "embedded", count: 104 },
      { doc_type: "Fato Relevante", status: "superseded", count: 2 },
      { doc_type: "Apresentações", status: "archived", count: 87 },
      { doc_type: "Apresentações", status: "superseded", count: 13 },
      { doc_type: "Press-release", status: "downloaded", count: 3 },
      { doc_type: "Press-release", status: "failed", count: 1 },
    ]);
    expect(types.map((t) => t.docType)).toEqual(["Fato Relevante", "Apresentações", "Press-release"]);
    expect(types[1]).toMatchObject({ parked: 100, searchable: 0, total: 100 });
    expect(totals).toEqual({ searchable: 104, progress: 3, parked: 102, failed: 1, total: 210 });
  });

  it("shows the KPIs, the quota meter and a failure with an icon", async () => {
    const { OpsPage } = await import("../pages/OpsPage");
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        Promise.resolve(
          url.endsWith("/usage")
            ? Response.json({ calls_today: 400, daily_limit: 450, calls_last_minute: 0, minute_limit: 14, resets_at: "2026-12-04T08:00:00Z" })
            : url.endsWith("/sources")
              ? Response.json({ checked_on: "2026-12-09", sources: [] })
              : url.endsWith("/documents/summary")
              ? Response.json([
                  { doc_type: "Press-release", status: "embedded", count: 32 },
                  { doc_type: "Press-release", status: "failed", count: 2 },
                ])
              : Response.json([]),
        ),
      ),
    );
    renderWithClient(<OpsPage />);
    expect(await screen.findByText("de 34 documentos coletados")).toBeInTheDocument();
    expect(screen.getByText("use Reprocessar falhas")).toBeInTheDocument();
    expect(await screen.findByRole("meter", { name: /Gemini/ })).toHaveAttribute("aria-valuenow", "50");
    expect(screen.getByRole("img", { name: "Press-release: Pesquisável 32, Com falha 2" })).toBeInTheDocument();
  });
});

describe("shortcuts", () => {
  it("company chips swap the examples and an example fills the question", async () => {
    const { QuestionForm } = await import("../components/QuestionForm");
    render(<QuestionForm busy={false} onSubmit={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Itaú ITUB4" }));
    await userEvent.click(screen.getByRole("button", { name: /carteira de crédito do Itaú no 3T26/ }));
    expect(screen.getByLabelText("Pergunta")).toHaveValue("Como evoluiu a carteira de crédito do Itaú no 3T26?");
    expect(screen.getByLabelText("Pergunta")).toHaveFocus();
  });

  it("'/' focuses the question unless the user is typing", async () => {
    const { QuestionForm } = await import("../components/QuestionForm");
    render(<QuestionForm busy={false} onSubmit={() => {}} />);
    await userEvent.keyboard("/");
    expect(screen.getByLabelText("Pergunta")).toHaveFocus();
    await userEvent.keyboard("/");
    expect(screen.getByLabelText("Pergunta")).toHaveValue("/");
  });

  it("the theme button cycles system, light, dark and remembers it", async () => {
    const { ThemeToggle } = await import("../components/ThemeToggle");
    localStorage.clear();
    render(<ThemeToggle />);
    await userEvent.click(screen.getByRole("button", { name: /Tema do sistema/ }));
    expect(document.documentElement.dataset.theme).toBe("light");
    await userEvent.click(screen.getByRole("button", { name: /Tema claro/ }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("analista-b3-theme")).toBe("dark");
    await userEvent.click(screen.getByRole("button", { name: /Tema escuro/ }));
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });
});

describe("cvmUrl", () => {
  it.each([
    ["https://www.rad.cvm.gov.br/doc/1234", true],
    ["https://dados.cvm.gov.br/x", true],
    ["http://www.rad.cvm.gov.br/doc/1234", false], // HTTPS only
    ["https://evilcvm.gov.br/x", false], // the dot matters
    ["https://cvm.gov.br@evil.com/x", false], // the host here is evil.com
    ["javascript:alert(1)", false],
    ["not a url", false],
  ])("%s -> allowed: %s", (url, allowed) => {
    expect(cvmUrl(url) !== null).toBe(allowed);
  });
});

describe("PassageCard", () => {
  const passage = askResult.passages[0];

  it("links to the original on CVM", () => {
    renderWithClient(<PassageCard p={passage} />);
    expect(screen.getByRole("link", { name: "Original na CVM" })).toHaveAttribute(
      "href",
      passage.source_url,
    );
  });

  it("shows no link when the source URL is not CVM's", () => {
    renderWithClient(<PassageCard p={{ ...passage, source_url: "https://phishing.example/login" }} />);
    expect(screen.queryByRole("link", { name: "Original na CVM" })).toBeNull();
    // The PDF we store is still one click away.
    expect(screen.getByRole("link", { name: /Abrir na p\./ })).toBeInTheDocument();
  });
});

describe("leaving the Perguntas page", () => {
  it("keeps the question, the mode and the company for the way back", async () => {
    // /companies for the board; nothing else is called.
    vi.stubGlobal("fetch", vi.fn(async () => new Response("[]", { headers: { "Content-Type": "application/json" } })));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    // The router unmounts the page on navigation: here it is swapped for another one.
    const app = (page: React.ReactNode) => (
      <QueryClientProvider client={client}>
        <AskSessionProvider>{page}</AskSessionProvider>
      </QueryClientProvider>
    );
    const { rerender } = render(app(<AskPage />));
    await userEvent.click(screen.getByRole("radio", { name: "Agente" }));
    await userEvent.click(screen.getByRole("button", { name: "Itaú ITUB4" }));
    await userEvent.type(screen.getByLabelText("Pergunta"), "Qual o P/L?");

    rerender(app(<p>Operação</p>));
    expect(screen.queryByLabelText("Pergunta")).toBeNull();
    rerender(app(<AskPage />));

    expect(screen.getByLabelText("Pergunta")).toHaveValue("Qual o P/L?");
    expect(screen.getByRole("radio", { name: "Agente" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Itaú ITUB4" })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("home and guide", () => {
  it("the home page leads to the question page", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("[]", { headers: { "Content-Type": "application/json" } })));
    const { MemoryRouter } = await import("react-router");
    const { HomePage } = await import("../pages/HomePage");
    renderWithClient(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: /Começar a perguntar/ })).toHaveAttribute("href", "/perguntas");
    expect(screen.getByRole("heading", { name: "Como funciona" })).toBeInTheDocument();
  });

  it("the home page teaches every tab, each linked to it", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("[]", { headers: { "Content-Type": "application/json" } })));
    const { MemoryRouter } = await import("react-router");
    const { HomePage } = await import("../pages/HomePage");
    renderWithClient(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    );
    const guide = screen.getByRole("region", { name: "Como usar a plataforma?" });
    const links = within(guide)
      .getAllByRole("link")
      .map((a) => [a.textContent, a.getAttribute("href")]);
    expect(links).toEqual([
      ["Início", "/"],
      ["Perguntas", "/perguntas"],
      ["Fórum", "/forum"],
      ["Impacto", "/impacto"],
      ["Rede", "/rede"],
      ["Operação", "/operacao"],
    ]);
  });

  it("the tabs show only their names, no key hints", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { headers: { "Content-Type": "application/json" } })));
    const { MemoryRouter } = await import("react-router");
    const { Layout } = await import("../components/Layout");
    renderWithClient(
      <MemoryRouter>
        <Layout />
      </MemoryRouter>,
    );
    const tabs = within(screen.getByRole("navigation")).getAllByRole("link");
    expect(tabs.map((t) => t.textContent)).toEqual(["Início", "Perguntas", "Fórum", "Impacto", "Rede", "Operação"]);
  });

  it("'Como usar' starts open, collapses, and remembers it", async () => {
    const { HowToPanel } = await import("../components/HowToPanel");
    localStorage.clear();
    const { unmount } = render(<HowToPanel />);
    const toggle = screen.getByRole("button", { name: /Como usar/ });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("heading", { name: "Confira a fonte" })).toBeInTheDocument();

    await userEvent.click(toggle);
    expect(screen.queryByRole("heading", { name: "Confira a fonte" })).toBeNull();
    unmount();
    render(<HowToPanel />);
    expect(screen.getByRole("button", { name: /Como usar/ })).toHaveAttribute("aria-expanded", "false");
  });
});

describe("slash commands", () => {
  it("only a leading slash opens the menu: 'P/L' is a question", async () => {
    const { commandQuery } = await import("../lib/commands");
    expect(commandQuery("/lu")).toBe("lu");
    expect(commandQuery("/")).toBe("");
    expect(commandQuery("Qual o P/L da Vale?")).toBeNull();
    expect(commandQuery("/lucro da Vale")).toBeNull(); // a space ends the command
  });

  it("typing filters, Enter fills the question for the picked company", async () => {
    const { QuestionForm } = await import("../components/QuestionForm");
    const onSubmit = vi.fn();
    render(<QuestionForm busy={false} onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Itaú ITUB4" }));
    await userEvent.type(screen.getByLabelText("Pergunta"), "/luc");

    expect(screen.getByRole("listbox", { name: "Comandos" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /\/lucro/ })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Enter}");

    expect(screen.queryByRole("listbox")).toBeNull();
    expect(screen.getByLabelText("Pergunta")).toHaveValue("Qual foi o lucro líquido do Itaú no 3T26?");
    expect(onSubmit).not.toHaveBeenCalled(); // picking a command never sends
  });

  it("/agente switches the mode, arrows move, Esc closes", async () => {
    const { QuestionForm } = await import("../components/QuestionForm");
    render(<QuestionForm busy={false} onSubmit={() => {}} />);
    const field = screen.getByLabelText("Pergunta");

    await userEvent.type(field, "/ag{Enter}");
    expect(screen.getByRole("radio", { name: "Agente" })).toBeChecked();
    expect(field).toHaveValue("");

    await userEvent.type(field, "/");
    const first = screen.getAllByRole("option")[0];
    await userEvent.keyboard("{ArrowDown}");
    expect(first).toHaveAttribute("aria-selected", "false");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(field).toHaveValue("/");
  });
});

describe("forum", () => {
  const topic = {
    id: 7,
    created_at: "2026-12-04T12:00:00Z",
    last_activity_at: "2026-12-04T12:00:00Z",
    title: "Dúvida sobre o 4T",
    nickname: "ana",
    ticker: "PETR4",
    reply_count: 2,
    solved: true,
    hidden: false,
    body: '<img src=x onerror="alert(1)"> veja https://phishing.example',
    solution_reply_id: 2,
    replies: [
      { id: 1, created_at: "2026-12-04T12:01:00Z", nickname: null, body: null, is_staff: false, hidden: true },
      { id: 2, created_at: "2026-12-04T12:02:00Z", nickname: "Luiz", body: "É DFP menos ITR.", is_staff: true, hidden: false },
    ],
  };

  it("shows a post as plain text: no HTML, no clickable link", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(topic), { headers: { "Content-Type": "application/json" } })));
    const { MemoryRouter, Route, Routes } = await import("react-router");
    const { ForumTopicPage } = await import("../pages/ForumTopicPage");
    renderWithClient(
      <MemoryRouter initialEntries={["/forum/7"]}>
        <Routes>
          <Route path="/forum/:id" element={<ForumTopicPage />} />
        </Routes>
      </MemoryRouter>,
    );
    // The markup is on screen as characters; no <img> was created from it.
    expect(await screen.findByText(/<img src=x onerror="alert\(1\)">/)).toBeInTheDocument();
    expect(document.querySelector("article img")).toBeNull();
    expect(screen.queryByRole("link", { name: /phishing/ })).toBeNull();

    // A hidden reply keeps its place without its text; the team's reply has its badge.
    expect(screen.getByText("Resposta removida pela moderação.")).toBeInTheDocument();
    expect(screen.getByText("Equipe")).toBeInTheDocument();
    expect(screen.getByText("✓ solução")).toBeInTheDocument();
  });

  it("a refused post says why, and the forum's limit names posts", async () => {
    const { apiError } = await import("../api/client");
    const refused = await apiError(
      new Response(JSON.stringify({ detail: [{ msg: "Value error, apelido reservado à equipe" }] }), { status: 422 }),
    );
    expect(errorText(refused)).toBe("apelido reservado à equipe");
    expect(errorText(new ApiError(429, "limite", 600), "publicações")).toBe(
      "Limite de publicações atingido. Tente de novo em 10 min.",
    );
  });
});
