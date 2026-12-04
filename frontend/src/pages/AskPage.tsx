import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import { streamAgent } from "../api/sse";
import type { AgentEvent, AgentResult } from "../api/types";
import { AgentRun } from "../components/AgentRun";
import { AskAnswer } from "../components/AskAnswer";
import { ErrorMessage } from "../components/ErrorMessage";
import { type Mode, QuestionForm } from "../components/QuestionForm";

type Step = Extract<AgentEvent, { type: "step" | "tool_result" | "answering" }>;

export function AskPage() {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<Mode | null>(null);
  const ask = useMutation({
    mutationFn: api.ask,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["usage"] }),
  });

  // The agent streams its steps, so its state is built event by event.
  const [steps, setSteps] = useState<Step[]>([]);
  const [agentResult, setAgentResult] = useState<AgentResult | null>(null);
  const [agentError, setAgentError] = useState<unknown>(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);

  async function runAgent(question: string) {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setSteps([]);
    setAgentResult(null);
    setAgentError(null);
    setAgentBusy(true);
    try {
      await streamAgent(
        question,
        (event) => {
          if (event.type === "answer") setAgentResult(event.result);
          else if (event.type === "error")
            setAgentError(new ApiError(event.status, event.detail, event.retry_after ?? null));
          else setSteps((previous) => [...previous, event]);
        },
        controller.signal,
      );
    } catch (error) {
      if (!controller.signal.aborted) setAgentError(error);
    } finally {
      setAgentBusy(false);
      queryClient.invalidateQueries({ queryKey: ["usage"] });
    }
  }

  return (
    <div className="space-y-6">
      <QuestionForm
        busy={ask.isPending || agentBusy}
        onSubmit={(question, chosen) => {
          setMode(chosen);
          if (chosen === "ask") ask.mutate(question);
          else void runAgent(question);
        }}
      />

      {mode === "ask" && ask.isPending && (
        <p className="animate-pulse text-sm text-slate-400">Buscando nos documentos…</p>
      )}
      {mode === "ask" && ask.isError && <ErrorMessage error={ask.error} />}
      {mode === "ask" && ask.data && <AskAnswer result={ask.data} />}

      {mode === "agent" && (agentBusy || agentResult || steps.length > 0) && (
        <div className="space-y-2">
          <AgentRun steps={steps} result={agentResult} />
          {agentBusy && (
            <button
              type="button"
              onClick={() => abort.current?.abort()}
              className="text-xs text-slate-500 underline"
            >
              Cancelar
            </button>
          )}
        </div>
      )}
      {mode === "agent" && agentError !== null && <ErrorMessage error={agentError} />}
    </div>
  );
}
