import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import { streamAgent } from "../api/sse";
import type { AgentResult } from "../api/types";
import { AgentRun } from "../components/AgentRun";
import type { TimedStep } from "../lib/timeline";
import { AskAnswer } from "../components/AskAnswer";
import { AnswerSkeleton } from "../components/Skeleton";
import { ErrorMessage } from "../components/ErrorMessage";
import { type Mode, QuestionForm } from "../components/QuestionForm";

export function AskPage() {
  const queryClient = useQueryClient();
  // The board's numbers change only when new filings are processed: no refetching.
  const companies = useQuery({ queryKey: ["companies"], queryFn: api.companies, staleTime: Infinity });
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

  return (
    <div className="space-y-8">
      <QuestionForm
        busy={ask.isPending || agentBusy}
        companies={companies.data}
        compact={mode !== null}
        onSubmit={(question, chosen) => {
          setMode(chosen);
          if (chosen === "ask") ask.mutate(question);
          else void runAgent(question);
        }}
      />

      {mode === "ask" && ask.isPending && (
        <AnswerSkeleton label="Buscando nos documentos e nos números da CVM…" />
      )}
      {mode === "ask" && ask.isError && <ErrorMessage error={ask.error} />}
      {mode === "ask" && ask.data && <AskAnswer result={ask.data} />}

      {mode === "agent" && (agentBusy || agentResult || steps.length > 0) && (
        <div className="space-y-2">
          <AgentRun startedAt={startedAt} steps={steps} result={agentResult} finishedAt={finishedAt} />
          {agentBusy && (
            <button
              type="button"
              onClick={() => abort.current?.abort()}
              className="link text-xs text-muted"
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
