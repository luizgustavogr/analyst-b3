import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { AgentRun } from "../components/AgentRun";
import { AskAnswer } from "../components/AskAnswer";
import { AnswerSkeleton } from "../components/Skeleton";
import { ErrorMessage } from "../components/ErrorMessage";
import { HowToPanel } from "../components/HowToPanel";
import { QuestionForm } from "../components/QuestionForm";
import { pick } from "../i18n";
import { ask as askTexts } from "../i18n/ask";
import { useAskSession } from "../lib/askSession";

export function AskPage() {
  // The board's numbers change only when new filings are processed: no refetching.
  const companies = useQuery({ queryKey: ["companies"], queryFn: api.companies, staleTime: Infinity });
  // Draft, answer and agent run live above the routes: they survive a visit to Operação.
  const { draft, setDraft, mode, ask, agent, busy, submit, cancelAgent } = useAskSession();
  const t = pick(askTexts).page;

  return (
    <div className="space-y-8">
      <QuestionForm
        busy={busy}
        companies={companies.data}
        compact={mode !== null}
        draft={draft}
        onDraftChange={setDraft}
        guide={<HowToPanel />}
        onSubmit={submit}
      />

      {mode === "ask" && ask.isPending && (
        <AnswerSkeleton label={t.searching} />
      )}
      {mode === "ask" && ask.isError && <ErrorMessage error={ask.error} />}
      {mode === "ask" && ask.data && <AskAnswer result={ask.data} />}

      {mode === "agent" && (agent.busy || agent.result || agent.steps.length > 0) && (
        <div className="space-y-2">
          <AgentRun
            startedAt={agent.startedAt}
            steps={agent.steps}
            result={agent.result}
            finishedAt={agent.finishedAt}
          />
          {agent.busy && (
            <button type="button" onClick={cancelAgent} className="link text-xs text-muted">
              {t.cancel}
            </button>
          )}
        </div>
      )}
      {mode === "agent" && agent.error !== null && <ErrorMessage error={agent.error} />}
    </div>
  );
}
