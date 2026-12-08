"""Prices and payouts for app/impact: B3's COTAHIST closes + dados-b3 payout history.

Task sync_prices (daily, Celery Beat; also run by hand to backfill):
- Closes of the scoped tickers and the benchmark, from the first year an event
  needs (estimation window included) to today. Past years come from the yearly
  file once; recent sessions from the daily files, so the ~100 MB current-year
  file is downloaded only when many sessions are missing.
- Payouts, when market data is on (MARKET_DATA_ENABLED): each ticker's whole
  history, once a day, counted against the dados-b3 daily limit like any query.

Idempotent: closes are upserted by (ticker, session) and each ticker's payouts
are replaced as a whole.
"""

import io
import tempfile
import zipfile
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.cvm.scope import IMPACT_DOC_TYPES
from app.db.models import DailyPrice, Document, MarketCache, Payout
from app.db.session import SessionLocal
from app.market.cotahist import (
    BENCHMARK,
    Quote,
    annual_url,
    b3_client,
    daily_url,
    parse_cotahist,
)
from app.market.provider import MarketDataError
from app.market.service import SCOPED_TICKERS, get_provider, today
from app.workers.celery_app import celery_app

log = get_logger(__name__)

PRICE_TICKERS = SCOPED_TICKERS | {BENCHMARK}
# More missing sessions than this: one yearly file beats this many daily ones.
MAX_DAILY_FILES = 15
# Calendar days of history before the oldest event: ~140 sessions of estimation
# and gap need ~200 days; a year leaves room for holidays and missing sessions.
HISTORY_BEFORE_EVENTS = timedelta(days=365)
PAYOUTS_TOOL = "historico_proventos"  # its row in market_cache counts against the limit
# Share class of a ticker by its number, as dados-b3 labels it (tipo_acao).
SHARE_CLASS = {"3": "ON", "4": "PN", "5": "PNA", "6": "PNB", "11": "UNT"}


def share_class(ticker: str) -> str | None:
    number = ticker[4:]
    return SHARE_CLASS.get(number)


def _payout(record_date: str, kind: str, amount: float) -> dict[str, Any]:
    return {
        "record_date": date.fromisoformat(record_date),
        "kind": kind[:20],
        "amount": Decimal(str(amount)),
    }


def payout_rows(raw: dict[str, Any], ticker: str) -> list[dict[str, Any]]:
    """dados-b3's payouts of the ticker's class (it returns every class of the company)."""
    wanted = share_class(ticker)
    rows = [
        _payout(p["data_com"], p.get("tipo") or "?", p["valor"])
        for p in raw.get("proventos") or []
        if p.get("data_com") and p.get("valor") and p.get("tipo_acao") == wanted
    ]
    # Capital returns also leave the price ex; listed apart, for the ticker's class only.
    rows += [
        _payout(r["data_com"], "RESTITUICAO", r["valor"])
        for r in raw.get("restituicoes_de_capital") or []
        if r.get("data_com") and r.get("valor")
    ]
    return rows


def _upsert_quotes(db: Session, quotes: Iterable[Quote]) -> int:
    values = [{"ticker": q.ticker, "trade_date": q.trade_date, "close": q.close} for q in quotes]
    if values:
        stmt = insert(DailyPrice).values(values)
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=[DailyPrice.ticker, DailyPrice.trade_date],
                set_={"close": stmt.excluded.close},
            )
        )
        db.commit()
    return len(values)


def _quotes_in_zip(path_or_bytes: Path | bytes) -> list[Quote]:
    source = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes
    with zipfile.ZipFile(source) as zf, zf.open(zf.namelist()[0]) as member:
        return list(parse_cotahist(io.TextIOWrapper(member, encoding="latin-1"), PRICE_TICKERS))


def _load_year(db: Session, http: httpx.Client, year: int) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "cotahist.zip"
        # Streamed to disk: ~100 MB that don't need to sit in memory.
        with http.stream("GET", annual_url(year)) as response:
            response.raise_for_status()
            with path.open("wb") as file:
                for chunk in response.iter_bytes(chunk_size=1 << 20):
                    file.write(chunk)
        return _upsert_quotes(db, _quotes_in_zip(path))


def _load_day(db: Session, http: httpx.Client, day: date) -> int:
    response = http.get(daily_url(day))
    if response.status_code == 404:
        return 0  # holiday, or not published yet
    response.raise_for_status()
    return _upsert_quotes(db, _quotes_in_zip(response.content))


def first_year_needed(db: Session, current_year: int) -> int:
    oldest = db.scalar(
        select(func.min(Document.delivered_on)).where(Document.doc_type.in_(IMPACT_DOC_TYPES))
    )
    if oldest is None:
        return current_year - 1
    return (oldest - HISTORY_BEFORE_EVENTS).year


def _last_session(db: Session, year: int | None = None) -> date | None:
    query = select(func.max(DailyPrice.trade_date)).where(DailyPrice.ticker == BENCHMARK)
    if year is not None:
        query = query.where(func.extract("year", DailyPrice.trade_date) == year)
    return db.scalar(query)


def sync_closes(db: Session, http: httpx.Client, day: date) -> dict[str, int]:
    loaded = {"years": 0, "days": 0, "rows": 0}
    for year in range(first_year_needed(db, day.year), day.year):
        last = _last_session(db, year)
        if last is not None and last >= date(year, 12, 20):
            continue  # the year is in (the last sessions of December are there)
        loaded["rows"] += _load_year(db, http, year)
        loaded["years"] += 1

    last = _last_session(db)
    missing = []
    cursor = (last or date(day.year, 1, 1) - timedelta(days=1)) + timedelta(days=1)
    while cursor <= day:
        if cursor.weekday() < 5:
            missing.append(cursor)
        cursor += timedelta(days=1)
    if len(missing) > MAX_DAILY_FILES:
        loaded["rows"] += _load_year(db, http, day.year)
        loaded["years"] += 1
    else:
        for session in missing:
            rows = _load_day(db, http, session)
            loaded["rows"] += rows
            loaded["days"] += 1 if rows else 0
    return loaded


def sync_payouts(db: Session, day: date) -> dict[str, int]:
    """Each ticker's payout history, once a day. Skipped when market data is off."""
    settings = get_settings()
    if not settings.market_data_enabled:
        return {"skipped": 1}
    provider = get_provider()
    done = {"tickers": 0, "rows": 0}
    for ticker in sorted(SCOPED_TICKERS):
        fetched = db.scalar(
            select(func.count())
            .select_from(MarketCache)
            .where(
                MarketCache.provider == provider.name,
                MarketCache.tool == PAYOUTS_TOOL,
                MarketCache.ticker == ticker,
                MarketCache.fetched_on == day,
            )
        )
        if fetched:
            continue
        used = db.scalar(
            select(func.count())
            .select_from(MarketCache)
            .where(MarketCache.provider == provider.name, MarketCache.fetched_on == day)
        )
        if used >= settings.market_daily_limit:
            log.warning("payouts_daily_limit_reached", used=used)
            break
        try:
            raw = provider.fetch("dividendos", ticker)
        except MarketDataError as exc:
            log.warning("payouts_fetch_failed", ticker=ticker, error=str(exc))
            continue
        rows = payout_rows(raw, ticker)
        # One transaction: readers see the old history or the new one, never neither.
        db.execute(delete(Payout).where(Payout.ticker == ticker))
        if rows:
            db.execute(
                insert(Payout).values([{**r, "ticker": ticker, "fetched_on": day} for r in rows])
            )
        db.execute(
            insert(MarketCache)
            .values(
                provider=provider.name,
                tool=PAYOUTS_TOOL,
                ticker=ticker,
                fetched_on=day,
                payload={"rows": len(rows), "source": raw.get("citacao") or provider.name},
            )
            .on_conflict_do_nothing()
        )
        db.commit()
        done["tickers"] += 1
        done["rows"] += len(rows)
    return done


@celery_app.task(name="collect.sync_prices")
def sync_prices() -> dict[str, Any]:
    day = today()
    with SessionLocal() as db:
        with b3_client(get_settings().cvm_http_timeout_seconds) as http:
            closes = sync_closes(db, http, day)
        payouts = sync_payouts(db, day)
    log.info("prices_synced", closes=closes, payouts=payouts)
    return {"closes": closes, "payouts": payouts}
