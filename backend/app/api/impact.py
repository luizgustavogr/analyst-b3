"""GET /impact/{ticker}: how the price reacted to each material fact and earnings release.

Read-only, from our own tables (no LLM, no provider call): computed on request
by app/impact. The "Impacto" page and the badges on cited filings use it.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.impact import study
from app.impact.service import EventImpact, company_impact

router = APIRouter(prefix="/impact", tags=["impact"])

DbSession = Annotated[Session, Depends(get_db)]


class Method(BaseModel):
    """The parameters behind every number, shown with the results."""

    model: str = "market model (OLS against the benchmark)"
    event_window: tuple[int, int] = study.EVENT_WINDOW
    path_window: tuple[int, int] = study.PATH_WINDOW
    estimation_sessions: int = study.ESTIMATION_SESSIONS
    estimation_gap: int = study.ESTIMATION_GAP
    significance_z: float = study.SIGNIFICANCE_Z


class DocumentOut(BaseModel):
    id: int
    doc_type: str
    title: str | None


class PathPointOut(BaseModel):
    offset: int
    session: date
    abnormal_return: float


class StudyOut(BaseModel):
    day_zero: date
    car: float  # 0.031 = +3.1%
    z: float
    significant: bool
    window_sessions: int
    beta: float
    sigma: float
    estimation_sessions: int
    flags: list[str]
    path: list[PathPointOut]


class EventOut(BaseModel):
    delivered_on: date
    documents: list[DocumentOut]
    study: StudyOut | None  # null: not enough price history around the event


class ImpactOut(BaseModel):
    ticker: str
    name: str
    benchmark: str
    prices_through: date | None
    payouts_adjusted: bool
    method: Method
    events: list[EventOut]  # newest first


def _event(e: EventImpact) -> EventOut:
    s = e.study
    return EventOut(
        delivered_on=e.delivered_on,
        documents=[DocumentOut(id=d.id, doc_type=d.doc_type, title=d.title) for d in e.documents],
        study=None
        if s is None
        else StudyOut(
            day_zero=s.day_zero,
            car=round(s.car, 6),
            z=round(s.z, 3),
            significant=s.significant,
            window_sessions=s.window_sessions,
            beta=round(s.beta, 4),
            sigma=round(s.sigma, 6),
            estimation_sessions=s.estimation_sessions,
            flags=[f.value for f in s.flags],
            path=[
                PathPointOut(
                    offset=p.offset, session=p.session, abnormal_return=round(p.abnormal_return, 6)
                )
                for p in s.path
            ],
        ),
    )


@router.get("/{ticker}")
def get_impact(ticker: str, db: DbSession) -> ImpactOut:
    result = company_impact(db, ticker.upper())
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ticker fora da cobertura")
    return ImpactOut(
        ticker=result.ticker,
        name=result.name,
        benchmark=result.benchmark,
        prices_through=result.prices_through,
        payouts_adjusted=result.payouts_adjusted,
        method=Method(),
        events=[_event(e) for e in result.events],
    )
