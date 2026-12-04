import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import { streamAgent } from "../api/sse";
import type { AgentResult } from "../api/types";
import type { Mode } from "../components/QuestionForm";
import { type Draft, EMPTY_DRAFT } from "./draft";
import type { TimedStep } from "./timeline";

/**
 * Everything the Perguntas page shows, kept above the routes.
 *
 * The router unmounts a page when the user leaves it, and with it its state: the
 * text being typed and the answer on screen were gone on the way back from
 * Operação. Here they live as long as the app does (not across a reload), and an
 * answer still being written keeps arriving while the user is on another page.
 */
export function useAskSessionState() {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  // The mode of the last question sent (null: nothing sent yet), not of the draft.
  const [mode, setMode] = useState<Mode | null>(null);
  const ask = useMutation({
    mutationFn: api.ask,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["usage"] }),
  });

  // The agent streams its steps, so its state is built event by event, each stamped
  // with when it arrived (for the timeline's durations).
  const [startedAt, setStartedAt] = useState(0);
  const [steps, setSteps] = useState<TimedStep[]>([]);
  const [agentResult, setAgentResult] = useState<AgentResult | null>(null);
  const [finishedAt, setFinishedAt] = useState<number | null>(null);
  const [agentError, setAgentError] = useState<unknown>(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);

  async function runAgent(question: string) {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setStartedAt(performance.now());
    setSteps([]);
    setAgentResult(null);
    setFinishedAt(null);
    setAgentError(null);
    setAgentBusy(true);
    try {
      await streamAgent(
        question,
        (event) => {
          const at = performance.now();
          if (event.type === "answer") {
            setAgentResult(event.result);
            setFinishedAt(at);
          } else if (event.type === "error") {
            setAgentError(new ApiError(event.status, event.detail, event.retry_after ?? null));
          } else setSteps((previous) => [...previous, { ...event, at }]);
        },
        controller.signal,
      );
    } catch (error) {
      if (!controller.signal.aborted) setAgentError(error);
    } finally {
      setFinishedAt((value) => value ?? performance.now());
      setAgentBusy(false);
      queryClient.invalidateQueries({ queryKey: ["usage"] });
    }
  }

  return {
    draft,
    setDraft,
    mode,
    ask,
    agent: { startedAt, steps, result: agentResult, finishedAt, error: agentError, busy: agentBusy },
    busy: ask.isPending || agentBusy,
    submit(question: string, chosen: Mode) {
      setMode(chosen);
      if (chosen === "ask") ask.mutate(question);
      else void runAgent(question);
    },
    cancelAgent: () => abort.current?.abort(),
  };
}

export type AskSession = ReturnType<typeof useAskSessionState>;

export const AskSessionContext = createContext<AskSession | null>(null);

export function useAskSession(): AskSession {
  const session = useContext(AskSessionContext);
  if (!session) throw new Error("useAskSession needs an AskSessionProvider above it");
  return session;
}
