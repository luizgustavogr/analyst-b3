"""GET /sources: is every automatic collection up to date?

For each source, the date of the newest data we hold, against how old it may get
before something is wrong. Each source has its own tolerance: B3 doesn't trade on
weekends and holidays, FRED publishes Brent a few days late, Dalian stops for the
Chinese holidays (Golden Week is 8 days), Copom meets every ~45 days. Collections
that failed only show up in the logs; this is how the operations page sees them.

Read-only, from our own tables; public (no secrets, no document contents).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    CopomMeeting,
    DailyPrice,
    GdeltDay,
    IngestionJob,
    JobStatus,
    MarketCache,
)
from app.db.session import get_db
from app.events.service import COMPLETE_DAY
from app.market.cotahist import BENCHMARK
from app.market.macro import BRENT, IRON_ORE, USDBRL
from app.market.service import MARKET_TZ, today
from app.workers.dispatch import COLLECT_JOB
from app.workers.prices import PAYOUTS_TOOL

router = APIRouter(prefix="/sources", tags=["sources"])

DbSession = Annotated[Session, Depends(get_db)]

Status = Literal["ok", "late", "empty"]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    provider: str
    task: str  # the Celery task that refreshes it, and when
    max_age_days: int  # older than this: late
    latest: Callable[[Session], date | None]


def _price(ticker: str) -> Callable[[Session], date | None]:
    return lambda db: db.scalar(
        select(func.max(DailyPrice.trade_date)).where(DailyPrice.ticker == ticker)
    )


def _cvm(db: Session) -> date | None:
    finished = db.scalar(
        select(func.max(IngestionJob.finished_at)).where(
            IngestionJob.job_type == COLLECT_JOB, IngestionJob.status == JobStatus.SUCCEEDED
        )
    )
    return finished.astimezone(MARKET_TZ).date() if isinstance(finished, datetime) else None


def _copom(db: Session) -> date | None:
    return db.scalar(select(func.max(CopomMeeting.day)))


def _gdelt(db: Session) -> date | None:
    return db.scalar(select(func.max(GdeltDay.day)).where(GdeltDay.files >= COMPLETE_DAY))


def _payouts(db: Session) -> date | None:
    return db.scalar(
        select(func.max(MarketCache.fetched_on)).where(MarketCache.tool == PAYOUTS_TOOL)
    )


SOURCES = (
    Source("cvm", "Documentos da CVM", "dados abertos da CVM", "coleta diária, 07:00", 2, _cvm),
    Source("closes", "Cotações", "COTAHIST da B3", "preços, 07:30", 5, _price(BENCHMARK)),
    Source("payouts", "Proventos", "dados-b3", "preços, 07:30", 3, _payouts),
    Source("ptax", "Dólar (PTAX)", "Banco Central", "preços, 07:30", 5, _price(USDBRL)),
    Source("brent", "Petróleo Brent", "EIA via FRED", "preços, 07:30", 14, _price(BRENT)),
    Source("ore", "Minério de ferro", "Dalian via Sina", "preços, 07:30", 10, _price(IRON_ORE)),
    Source("copom", "Reuniões do Copom", "Banco Central", "eventos, 07:45", 60, _copom),
    Source("gdelt", "Notícias (GDELT)", "GDELT Project", "eventos, 07:45", 3, _gdelt),
)


def status_of(latest: date | None, day: date, max_age_days: int) -> tuple[Status, int | None]:
    if latest is None:
        return "empty", None
    age = (day - latest).days
    return ("late" if age > max_age_days else "ok"), age


class SourceOut(BaseModel):
    id: str
    name: str
    provider: str
    task: str
    latest: date | None
    age_days: int | None
    max_age_days: int
    status: Status


class SourcesOut(BaseModel):
    checked_on: date
    sources: list[SourceOut]


@router.get("")
def sources(db: DbSession) -> SourcesOut:
    day = today()
    out = []
    for s in SOURCES:
        latest = s.latest(db)
        state, age = status_of(latest, day, s.max_age_days)
        out.append(
            SourceOut(
                id=s.id,
                name=s.name,
                provider=s.provider,
                task=s.task,
                latest=latest,
                age_days=age,
                max_age_days=s.max_age_days,
                status=state,
            )
        )
    return SourcesOut(checked_on=day, sources=out)
