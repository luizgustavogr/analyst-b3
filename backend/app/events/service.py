"""The macro events of the market network's year and every asset's reaction to them.

The assets and the year are the market network's (app/network/service.py), so a
reaction can be drawn on the same tree. Computed on request and kept in memory
until a new session or a new source row arrives.
"""

import threading
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import CopomMeeting, DailyPrice, GdeltDay
from app.events.detect import Kind, MacroEvent, copom_events, news_spikes, shocks
from app.events.study import Reaction, react
from app.market.gdelt import SLOTS_PER_DAY
from app.market.macro import BRENT, IRON_ORE, USDBRL
from app.network.service import MarketNetwork, market_network

# Prices loaded before the year: the estimation window (130 sessions) and the
# shocks' lookback (120 returns), in calendar days with room to spare.
HISTORY_BEFORE = timedelta(days=260)
COMPLETE_DAY = int(SLOTS_PER_DAY * 0.9)  # a news day with fewer files read is left out
OVERLAP = timedelta(days=3)  # events this close share their window


@dataclass(frozen=True)
class EventReactions:
    event: MacroEvent
    reactions: dict[str, Reaction]  # code -> reaction; missing: not enough history
    overlaps: tuple[str, ...]  # ids of other events in the same window


@dataclass(frozen=True)
class MacroEvents:
    market: MarketNetwork
    events: list[EventReactions]  # most recent first
    news_days: int  # GDELT days read in the year (0: the backfill was never run)


_cache: dict[tuple, MacroEvents] = {}
_lock = threading.Lock()


def _closes(db: Session, codes: list[str], since: date) -> dict[str, list[tuple[date, float]]]:
    series: dict[str, list[tuple[date, float]]] = defaultdict(list)
    rows = db.execute(
        select(DailyPrice.ticker, DailyPrice.trade_date, DailyPrice.close)
        .where(DailyPrice.ticker.in_(codes), DailyPrice.trade_date >= since)
        .order_by(DailyPrice.ticker, DailyPrice.trade_date)
    )
    for ticker, day, close in rows:
        if close > 0:
            series[ticker].append((day, float(close)))
    return series


def detect_events(
    db: Session, closes: dict[str, list[tuple[date, float]]], start: date, end: date
) -> tuple[list[MacroEvent], int]:
    meetings = db.execute(
        select(CopomMeeting.number, CopomMeeting.day, CopomMeeting.title).order_by(CopomMeeting.day)
    ).all()
    news = db.execute(
        select(GdeltDay.day, GdeltDay.articles, GdeltDay.top_urls)
        .where(GdeltDay.files >= COMPLETE_DAY)
        .order_by(GdeltDay.day)
    ).all()
    events = [
        *copom_events(meetings),
        *shocks(closes.get(BRENT, []), Kind.OIL, "Petróleo Brent"),
        *shocks(closes.get(USDBRL, []), Kind.DOLLAR, "Dólar (PTAX)"),
        *shocks(closes.get(IRON_ORE, []), Kind.ORE, "Minério de ferro (Dalian)"),
        *news_spikes(news),
    ]
    in_year = [e for e in events if start <= e.effective_on <= end]
    news_days = sum(1 for d, _, _ in news if start <= d <= end)
    return sorted(in_year, key=lambda e: (e.effective_on, e.id), reverse=True), news_days


def macro_events(db: Session) -> MacroEvents | None:
    """None without the market network (less than half a year of prices)."""
    market = market_network(db)
    if market is None:
        return None
    key = (
        market.end,
        db.scalar(select(func.max(CopomMeeting.number))),
        db.scalar(select(func.max(GdeltDay.fetched_at))),
    )
    with _lock:
        if key in _cache:
            return _cache[key]

    codes = list(market.kinds)
    closes = _closes(db, codes, market.start - HISTORY_BEFORE)
    events, news_days = detect_events(db, closes, market.start, market.end)
    result = []
    for event in events:
        reactions = {
            code: r for code in codes if (r := react(closes.get(code, []), event.effective_on))
        }
        overlaps = tuple(
            o.id
            for o in events
            if o is not event and abs(o.effective_on - event.effective_on) <= OVERLAP
        )
        result.append(EventReactions(event, reactions, overlaps))
    value = MacroEvents(market=market, events=result, news_days=news_days)
    with _lock:
        _cache.clear()
        _cache[key] = value
    return value
