"""GET /events: macro events of the last year and how every asset of the market
network reacted to each one (constant-mean event study).

Read-only, from our own tables (no LLM, no provider call); see app/events.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.events import detect
from app.events.service import macro_events
from app.impact.study import (
    ESTIMATION_GAP,
    ESTIMATION_SESSIONS,
    EVENT_WINDOW,
    SIGNIFICANCE_Z,
)

router = APIRouter(prefix="/events", tags=["events"])

DbSession = Annotated[Session, Depends(get_db)]


class Method(BaseModel):
    model: str = "constant mean"
    event_window: tuple[int, int] = EVENT_WINDOW
    estimation_sessions: int = ESTIMATION_SESSIONS
    estimation_gap: int = ESTIMATION_GAP
    significance_z: float = SIGNIFICANCE_Z
    shock_sigmas: float = detect.SHOCK_SIGMAS
    shock_lookback: int = detect.SHOCK_LOOKBACK
    news_sigmas: float = detect.NEWS_SIGMAS
    news_lookback: int = detect.NEWS_LOOKBACK


class ReactionOut(BaseModel):
    code: str
    car: float
    z: float
    significant: bool
    flags: list[str]


class EventOut(BaseModel):
    id: str
    kind: str  # copom, oil, dollar, ore, news
    day: date
    effective_on: date
    title: str
    size: float | None
    urls: list[str]
    overlaps: list[str]
    reactions: list[ReactionOut]


class EventsOut(BaseModel):
    start: date
    end: date
    news_days: int
    method: Method
    events: list[EventOut]


@router.get("")
def get_events(db: DbSession) -> EventsOut:
    result = macro_events(db)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "sem um ano de preços para medir eventos")
    return EventsOut(
        start=result.market.start,
        end=result.market.end,
        news_days=result.news_days,
        method=Method(),
        events=[
            EventOut(
                id=e.event.id,
                kind=e.event.kind.value,
                day=e.event.day,
                effective_on=e.event.effective_on,
                title=e.event.title,
                size=e.event.size,
                urls=list(e.event.urls),
                overlaps=list(e.overlaps),
                reactions=[
                    ReactionOut(
                        code=code, car=r.car, z=r.z, significant=r.significant, flags=list(r.flags)
                    )
                    for code, r in e.reactions.items()
                ],
            )
            for e in result.events
        ],
    )
