"""Prices for app/impact and app/network: COTAHIST closes, macro series, payouts.

Task sync_prices (daily, Celery Beat; also run by hand to backfill):
- Closes and traded volume of every round-lot share and the benchmark, from the
  first year an event or the market network needs to today. Past years come
  from the yearly file once; recent sessions from the daily files, so the
  ~100 MB current-year file is downloaded only when many sessions are missing.
- Brent, the dollar and iron ore (app/market/macro.py), for the market network.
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
from app.market import macro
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
# The market network correlates the last 252 sessions: ~370 calendar days.
NETWORK_HISTORY = timedelta(days=400)
UPSERT_BATCH = 5000  # rows per INSERT: 4 columns stay well under Postgres' 65k parameters
SGS_MAX_SPAN = timedelta(days=3650)  # SGS serves at most 10 years of a daily series per call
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


def _upsert_closes(db: Session, values: list[dict[str, Any]]) -> int:
    for start in range(0, len(values), UPSERT_BATCH):
        stmt = insert(DailyPrice).values(values[start : start + UPSERT_BATCH])
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=[DailyPrice.ticker, DailyPrice.trade_date],
                set_={"close": stmt.excluded.close, "volume": stmt.excluded.volume},
            )
        )
    db.commit()
    return len(values)


def _upsert_quotes(db: Session, quotes: Iterable[Quote]) -> int:
    return _upsert_closes(
        db,
        [
            {"ticker": q.ticker, "trade_date": q.trade_date, "close": q.close, "volume": q.volume}
            for q in quotes
        ],
    )


def _quotes_in_zip(path_or_bytes: Path | bytes) -> list[Quote]:
    source = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes
    with zipfile.ZipFile(source) as zf, zf.open(zf.namelist()[0]) as member:
        lines = io.TextIOWrapper(member, encoding="latin-1")
        return list(parse_cotahist(lines, PRICE_TICKERS, round_lots=True))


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


def first_year_needed(db: Session, day: date) -> int:
    oldest = db.scalar(
        select(func.min(Document.delivered_on)).where(Document.doc_type.in_(IMPACT_DOC_TYPES))
    )
    network = (day - NETWORK_HISTORY).year
    if oldest is None:
        return min(day.year - 1, network)
    return min((oldest - HISTORY_BEFORE_EVENTS).year, network)


def _last_session(db: Session, year: int | None = None) -> date | None:
    query = select(func.max(DailyPrice.trade_date)).where(DailyPrice.ticker == BENCHMARK)
    if year is not None:
        query = query.where(func.extract("year", DailyPrice.trade_date) == year)
    return db.scalar(query)


def _loaded_without_volume(db: Session, year: int) -> bool:
    """Sessions stored before every round-lot share was kept: read the year again once."""
    return bool(
        db.scalar(
            select(func.count()).where(
                DailyPrice.ticker == BENCHMARK,
                func.extract("year", DailyPrice.trade_date) == year,
                DailyPrice.volume.is_(None),
            )
        )
    )


def sync_closes(db: Session, http: httpx.Client, day: date) -> dict[str, int]:
    loaded = {"years": 0, "days": 0, "rows": 0}
    for year in range(first_year_needed(db, day), day.year):
        last = _last_session(db, year)
        if last is not None and last >= date(year, 12, 20) and not _loaded_without_volume(db, year):
            continue  # the year is in (the last sessions of December are there)
        loaded["rows"] += _load_year(db, http, year)
        loaded["years"] += 1
    if _loaded_without_volume(db, day.year):
        loaded["rows"] += _load_year(db, http, day.year)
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


def sync_macro(db: Session, http: httpx.Client, day: date) -> dict[str, int]:
    """Brent and the dollar since the first year needed. Each refresh rewrites the
    window (a few thousand rows), so revised values are picked up too."""
    start = date(first_year_needed(db, day), 1, 1)
    response = http.get(macro.BRENT_URL)
    response.raise_for_status()
    points = [p for p in macro.parse_brent(response.text) if p.day >= start]
    cursor = start
    while cursor <= day:
        end = min(cursor + SGS_MAX_SPAN, day)
        response = http.get(macro.SGS_URL, params=macro.ptax_params(cursor, end))
        response.raise_for_status()
        points += macro.parse_ptax(response.json())
        cursor = end + timedelta(days=1)
    _upsert_closes(
        db,
        [
            {"ticker": p.series, "trade_date": p.day, "close": p.value, "volume": None}
            for p in points
        ],
    )
    return {s: sum(1 for p in points if p.series == s) for s in (macro.BRENT, macro.USDBRL)}


def sync_ore(db: Session, http: httpx.Client, day: date) -> int:
    """Iron ore since the first year needed. One request answers the whole history
    (about 3,000 sessions since 2013); kept apart so its unofficial feed fails alone."""
    start = date(first_year_needed(db, day), 1, 1)
    response = http.get(macro.ORE_URL)
    response.raise_for_status()
    points = [p for p in macro.parse_ore(response.json()) if start <= p.day <= day]
    _upsert_closes(
        db,
        [
            {"ticker": p.series, "trade_date": p.day, "close": p.value, "volume": None}
            for p in points
        ],
    )
    return len(points)


@celery_app.task(name="collect.sync_prices")
def sync_prices() -> dict[str, Any]:
    day = today()
    timeout = get_settings().cvm_http_timeout_seconds
    with SessionLocal() as db:
        with b3_client(timeout) as http:
            closes = sync_closes(db, http, day)
        try:
            with macro.macro_client(timeout) as http:
                macro_rows = sync_macro(db, http, day)
        except (httpx.HTTPError, ValueError) as exc:
            # The network shows the macro series it has; the closes above still count.
            log.warning("macro_sync_failed", error=repr(exc))
            db.rollback()
            macro_rows = {"failed": 1}
        try:
            with macro.macro_client(timeout) as http:
                macro_rows[macro.IRON_ORE] = sync_ore(db, http, day)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("ore_sync_failed", error=repr(exc))
            db.rollback()
            macro_rows[macro.IRON_ORE] = -1
        payouts = sync_payouts(db, day)
    log.info("prices_synced", closes=closes, macro=macro_rows, payouts=payouts)
    return {"closes": closes, "macro": macro_rows, "payouts": payouts}
