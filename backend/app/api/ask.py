"""Questions answered from CVM documents, with citations.

POST /ask answers synchronously (one LLM call at most); GET /usage shows how
much of the free-tier LLM quota is left today.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.service import AgentResult, run_agent
from app.core.logging import get_logger
from app.db.session import get_db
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


class UsageOut(BaseModel):
    calls_today: int
    daily_limit: int
    calls_last_minute: int
    minute_limit: int
    resets_at: datetime


@router.post("/ask")
def ask(request: AskRequest, db: DbSession) -> AskResult:
    try:
        return answer_question(db, request.question.strip())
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


@router.post("/agent")
def agent(request: AskRequest, db: DbSession) -> AgentResult:
    """Research agent: prices, multiples, calculations and multi-step questions.
    Costs 2 LLM calls on a typical question, at most AGENT_MAX_LLM_CALLS (4)."""
    try:
        return run_agent(db, request.question.strip())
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
