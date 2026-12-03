"""get_market_data: provider + daily cache + daily limit, for the scoped companies only."""

from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.cvm.scope import COMPANIES
from app.db.models import MarketCache
from app.market.provider import DadosB3Provider, MarketDataError, MarketProvider
from app.market.trim import KINDS, TRIMMERS

# Market dates follow B3's calendar.
MARKET_TZ = ZoneInfo("America/Sao_Paulo")

SCOPED_TICKERS = {t for c in COMPANIES.values() for t in c.tickers}


class MarketLimitExceeded(MarketDataError):
    """Our daily limit for provider queries is reached (cached data still works)."""


@dataclass(frozen=True)
class MarketData:
    kind: str
    ticker: str
    data: dict[str, Any]
    source: str
    fetched_on: date
    cached: bool


@lru_cache
def get_provider() -> MarketProvider:
    s = get_settings()
    return DadosB3Provider(s.market_provider_url, s.market_timeout_seconds)


def today() -> date:
    return datetime.now(MARKET_TZ).date()


def get_market_data(db: Session, kind: str, ticker: str) -> MarketData:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}; use one of {KINDS}")
    ticker = ticker.upper()
    if ticker not in SCOPED_TICKERS:
        # The product covers these companies; quoting others would give half-answers
        # (no documents, no CVM figures) and spend the provider's free quota.
        raise ValueError(f"{ticker} is not one of the covered tickers: {sorted(SCOPED_TICKERS)}")

    provider = get_provider()
    day = today()
    cached = db.scalar(
        select(MarketCache).where(
            MarketCache.provider == provider.name,
            MarketCache.tool == kind,
            MarketCache.ticker == ticker,
            MarketCache.fetched_on == day,
        )
    )
    if cached is not None:
        return _from_payload(kind, ticker, cached.payload, day, cached=True)

    fetched_today = db.scalar(
        select(func.count())
        .select_from(MarketCache)
        .where(MarketCache.provider == provider.name, MarketCache.fetched_on == day)
    )
    if fetched_today >= get_settings().market_daily_limit:
        raise MarketLimitExceeded(f"{provider.name}: daily limit reached ({fetched_today})")

    raw = provider.fetch(kind, ticker)
    payload = {"data": TRIMMERS[kind](raw), "source": raw.get("citacao") or provider.name}
    db.execute(
        insert(MarketCache)
        .values(provider=provider.name, tool=kind, ticker=ticker, fetched_on=day, payload=payload)
        .on_conflict_do_nothing()  # a concurrent request fetched it first: same day, same data
    )
    db.commit()
    return _from_payload(kind, ticker, payload, day, cached=False)


def _from_payload(
    kind: str, ticker: str, payload: dict[str, Any], day: date, cached: bool
) -> MarketData:
    return MarketData(kind, ticker, payload["data"], payload["source"], day, cached)
