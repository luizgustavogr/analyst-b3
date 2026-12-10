"""Questions answered from CVM documents, with citations.

POST /ask answers synchronously (one LLM call at most); GET /usage shows how
much of the free-tier LLM quota is left today. Every route that calls the LLM
counts against the client's daily limit first (app/api/limits.py).
"""

import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.service import AgentResult, agent_events, run_agent
from app.api.limits import limit_client
from app.core.language import DEFAULT_LANGUAGE, Language
from app.core.logging import get_logger
from app.db.session import SessionLocal, get_db
from app.llm import quota
from app.llm.provider import LLMNotConfigured
from app.rag.service import AskResult, LLMFailed, answer_question

router = APIRouter(tags=["questions"])
log = get_logger(__name__)

DbSession = Annotated[Session, Depends(get_db)]


class AskRequest(BaseModel):
    question: str = Field(
        min_length=3,
        max_length=500,
        examples=["Qual foi o lucro líquido da Petrobras no 4T25?"],
    )
    # The answer's language (the interface's); the filings searched stay in Portuguese.
    language: Language = DEFAULT_LANGUAGE


class UsageOut(BaseModel):
    calls_today: int
    daily_limit: int
    calls_last_minute: int
    minute_limit: int
    resets_at: datetime


@router.post("/ask", dependencies=[Depends(limit_client)])
def ask(request: AskRequest, db: DbSession) -> AskResult:
    try:
        return answer_question(db, request.question.strip(), language=request.language)
    except quota.QuotaExceeded as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"limite {exc.scope} de chamadas ao LLM atingido; tente em {exc.retry_after_seconds}s",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except LLMNotConfigured as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except LLMFailed as exc:
        log.exception("ask_llm_failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "falha ao consultar o LLM") from exc


@router.get("/usage")
def get_usage(db: DbSession) -> UsageOut:
    u = quota.usage(db)
    return UsageOut(
        calls_today=u.calls_today,
        daily_limit=u.daily_limit,
        calls_last_minute=u.calls_last_minute,
        minute_limit=u.minute_limit,
        resets_at=u.resets_at,
    )


@router.post("/agent", dependencies=[Depends(limit_client)])
def agent(request: AskRequest, db: DbSession) -> AgentResult:
    """Research agent: prices, multiples, calculations and multi-step questions.
    Costs 2 LLM calls on a typical question, at most AGENT_MAX_LLM_CALLS (4)."""
    try:
        return run_agent(db, request.question.strip(), language=request.language)
    except quota.QuotaExceeded as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"limite {exc.scope} de chamadas ao LLM atingido; tente em {exc.retry_after_seconds}s",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except LLMNotConfigured as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except Exception as exc:  # the LLM call or the graph failed
        log.exception("agent_failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "falha ao executar o agente") from exc


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/agent/stream", dependencies=[Depends(limit_client)])
def agent_stream(request: AskRequest) -> StreamingResponse:
    """The agent's steps as Server-Sent Events, as they happen, ending with an `answer`
    event that carries the same result /agent returns.

    The HTTP status is sent before the agent runs, so failures come as an `error`
    event with the status the plain route would use (429 with retry_after, 503, 502).
    """
    question = request.question.strip()

    def events():
        # Its own session: the request's may be closed before the stream ends.
        with SessionLocal() as db:
            try:
                for event in agent_events(db, question, language=request.language):
                    if event["type"] == "answer":
                        yield _sse("answer", event["result"].model_dump(mode="json"))
                    else:
                        yield _sse(event["type"], event)
            except quota.QuotaExceeded as exc:
                yield _sse(
                    "error",
                    {
                        "status": 429,
                        "detail": f"limite {exc.scope} de chamadas ao LLM atingido",
                        "retry_after": exc.retry_after_seconds,
                    },
                )
            except LLMNotConfigured as exc:
                yield _sse("error", {"status": 503, "detail": str(exc)})
            except Exception:
                log.exception("agent_stream_failed")
                yield _sse("error", {"status": 502, "detail": "falha ao executar o agente"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # No caching or proxy buffering: each event must reach the browser right away.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
