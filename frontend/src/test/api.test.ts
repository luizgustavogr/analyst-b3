import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, pdfUrl } from "../api/client";
import { parseSse, streamAgent } from "../api/sse";
import type { AgentEvent } from "../api/types";

/** A response body that arrives in the given chunks, like a real network stream. */
function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("pdfUrl", () => {
  it("opens the stored PDF at the first cited page", () => {
    expect(pdfUrl(42, "6-7")).toBe("/api/documents/42/pdf#page=6");
    expect(pdfUrl(42, "3")).toBe("/api/documents/42/pdf#page=3");
  });
});

describe("parseSse", () => {
  it("rebuilds events cut anywhere by the network", async () => {
    const stream = streamOf(['event: step\ndata: {"a"', ':1}\n\nevent: ans', 'wer\ndata: {"b":2}\n\n']);
    const events = [];
    for await (const e of parseSse(stream)) events.push(e);
    expect(events).toEqual([
      { event: "step", data: '{"a":1}' },
      { event: "answer", data: '{"b":2}' },
    ]);
  });
});

describe("streamAgent", () => {
  it("takes the event type from the SSE event name", async () => {
    const body = streamOf([
      'event: step\ndata: {"type":"step","tool":"metricas_cvm","args":{}}\n\n',
      'event: error\ndata: {"status":429,"detail":"limite","retry_after":120}\n\n',
    ]);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body)));
    const events: AgentEvent[] = [];
    await streamAgent("P/L da Petrobras?", (e) => events.push(e));
    expect(events.map((e) => e.type)).toEqual(["step", "error"]);
    expect(events[1]).toMatchObject({ status: 429, retry_after: 120 });
  });
});

describe("api", () => {
  it("sends the admin token only on protected calls and surfaces the API detail", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(Response.json({ detail: "token inválido" }, { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);
    const error = await api.retryFailed("segredo").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 401, message: "token inválido" });
    expect(fetchMock.mock.calls[0][1].headers["X-Admin-Token"]).toBe("segredo");
  });

  it("reads Retry-After on a 429", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        Response.json({ detail: "quota" }, { status: 429, headers: { "Retry-After": "90" } }),
      ),
    );
    await expect(api.ask("lucro da Vale?")).rejects.toMatchObject({ status: 429, retryAfter: 90 });
  });
});
