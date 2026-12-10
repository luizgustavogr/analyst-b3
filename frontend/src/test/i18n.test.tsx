import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { setLang } from "../i18n";
import { matchCommands } from "../lib/commands";
import { EMPTY_DRAFT } from "../lib/draft";
import { errorText } from "../lib/errors";
import { eventTitle } from "../lib/events";
import { formatDate, metricLabel, quarter } from "../lib/format";

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });

afterEach(() => vi.unstubAllGlobals());

describe("in English", () => {
  beforeEach(() => setLang("en"));

  it("formats dates, quarters and metrics the English way", () => {
    expect(formatDate("2026-09-30")).toBe("Sep 30, 2026");
    expect(quarter("2026-09-30")).toBe("3Q26");
    expect(metricLabel("lucro_liquido")).toBe("net income");
  });

  it("names the commands in English and writes the question in English", () => {
    const [profit] = matchCommands("prof");
    expect(profit.name).toBe("profit");
    const draft = profit.apply({ draft: EMPTY_DRAFT, quarter: "3Q26" });
    expect(draft.question).toBe("What was Petrobras' net income in 3Q26?");
    expect(matchCommands("lucro")).toEqual([]);
  });

  it("explains errors in English", () => {
    expect(errorText(new TypeError("Failed to fetch"))).toBe("Could not reach the API.");
  });

  it("asks the API for an answer in English", async () => {
    const fetchMock = vi.fn(async (_url: string, _init: RequestInit) => json({}));
    vi.stubGlobal("fetch", fetchMock);
    await api.ask("What was Vale's revenue in 3Q26?");
    const body = JSON.parse(String(fetchMock.mock.calls[0][1].body));
    expect(body).toEqual({ question: "What was Vale's revenue in 3Q26?", language: "en" });
  });
});

describe("language switch", () => {
  it("defaults to English when nothing was chosen", async () => {
    localStorage.clear();
    vi.resetModules();
    const fresh = await import("../i18n");
    expect(fresh.getLang()).toBe("en");
  });

  it("the button beside the theme switches to Portuguese and back, and remembers it", async () => {
    // The same module instance the Layout imports (the test above reset the modules).
    const { getLang, setLang } = await import("../i18n");
    setLang("en");
    vi.stubGlobal("fetch", vi.fn(async () => json({})));
    const { MemoryRouter } = await import("react-router");
    const { Layout } = await import("../components/Layout");
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <Layout />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByRole("link", { name: "Ask" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Mudar para português" }));
    expect(getLang()).toBe("pt");
    expect(localStorage.getItem("analista-b3-lang")).toBe("pt");
    expect(document.documentElement.lang).toBe("pt-BR");
    expect(screen.getByRole("link", { name: "Perguntas" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Switch to English" }));
    expect(getLang()).toBe("en");
    expect(document.documentElement.lang).toBe("en");
  });
});

describe("macro event titles", () => {
  const base = { day: "2026-11-27", effective_on: "2026-11-27", urls: [], overlaps: [], reactions: [] };

  it("are rebuilt in English from the event's fields", () => {
    setLang("en");
    expect(eventTitle({ ...base, id: "dollar-2026-11-27", kind: "dollar", title: "Dólar (PTAX) −3,5% no dia", size: -0.035 })).toBe(
      "Dollar (PTAX) −3.5% on the day",
    );
    expect(eventTitle({ ...base, id: "copom-282", kind: "copom", title: "Copom (282ª reunião): Copom mantém a Selic", size: null })).toBe(
      "Copom meeting #282",
    );
    expect(
      eventTitle({ ...base, id: "news-2026-10-26", kind: "news", title: "Pico de notícias sobre o Brasil: 314 matérias (8,4 desvios acima do normal)", size: 8.4 }),
    ).toBe("Spike in news about Brazil: 314 stories (8.4 standard deviations above normal)");
  });

  it("stay as the API wrote them in Portuguese", () => {
    expect(eventTitle({ ...base, id: "oil-2026-11-04", kind: "oil", title: "Petróleo Brent −14,2% no dia", size: -0.142 })).toBe(
      "Petróleo Brent −14,2% no dia",
    );
  });
});
