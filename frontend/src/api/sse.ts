import { getLang } from "../i18n";
import { API, ApiError, apiError } from "./client";
import type { AgentEvent } from "./types";

/**
 * Splits a Server-Sent Events text stream into (event, data) pairs. Chunks from the
 * network can cut an event anywhere, so incomplete text is kept until a blank line
 * ("\n\n") closes the event.
 */
export async function* parseSse(
  stream: ReadableStream<Uint8Array>,
): AsyncGenerator<{ event: string; data: string }> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data.push(line.slice(6));
      }
      if (data.length) yield { event, data: data.join("\n") };
    }
  }
}

/**
 * POST /agent/stream and report each step as it happens. EventSource can't send a
 * POST body, so this reads the response stream with fetch.
 */
export async function streamAgent(
  question: string,
  onEvent: (event: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API}/agent/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, language: getLang() }),
    signal,
  });
  // Refusals before the stream starts (e.g. the per-client limit) are plain HTTP errors.
  if (!response.ok) throw await apiError(response);
  if (!response.body) throw new ApiError(response.status, response.statusText);
  for await (const { event, data } of parseSse(response.body)) {
    const payload = JSON.parse(data);
    // The SSE event name is the type; the error payload doesn't repeat it.
    onEvent(event === "answer" ? { type: "answer", result: payload } : { ...payload, type: event });
  }
}
