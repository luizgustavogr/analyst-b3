"""The market network as of the last session: which assets, their returns, the graph.

The universe: the TOP_SHARES most traded shares of the window (one class per
company, the covered companies always in), the Ibovespa (BOVA11) and the macro
series. Computed on request and kept in memory per last session: it changes
once a day, when sync_prices brings a new session.
"""

import threading
from dataclasses import dataclass
from datetime import date

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cvm.scope import COMPANIES
from app.db.models import DailyPrice
from app.market.cotahist import BENCHMARK
from app.market.macro import BRENT, IRON_ORE, MACRO_SERIES, USDBRL
from app.network.graph import Network, build_network

WINDOW_SESSIONS = 252  # one year of B3 sessions
TOP_SHARES = 40
MIN_PRESENCE = 0.9  # a share must trade in 90% of the window's sessions
# One day's move this large is most likely a split or a bonus issue (prices are
# not adjusted): it is dropped, or it would dominate the correlation.
MAX_DAILY_MOVE = 0.20
COVERED = [c.quote_ticker for c in COMPANIES.values() if c.quote_ticker]


@dataclass(frozen=True)
class MarketNetwork:
    start: date  # first session of the window
    end: date  # last session
    sessions: int
    kinds: dict[str, str]  # code -> "stock", "index" or "macro"
    volume: dict[str, float]  # code -> R$ traded in the window (shares only)
    network: Network


_cache: dict[date, MarketNetwork] = {}
_lock = threading.Lock()


def window_sessions(db: Session) -> list[date]:
    rows = db.scalars(
        select(DailyPrice.trade_date)
        .where(DailyPrice.ticker == BENCHMARK)
        .order_by(DailyPrice.trade_date.desc())
        .limit(WINDOW_SESSIONS + 1)  # one more: the first return needs the day before
    ).all()
    return sorted(rows)


def pick_shares(db: Session, start: date, end: date, sessions: int) -> dict[str, float]:
    """The most traded share of each company, top TOP_SHARES by volume, covered ones forced in."""
    rows = db.execute(
        select(DailyPrice.ticker, func.count(), func.sum(DailyPrice.volume))
        .where(
            DailyPrice.trade_date.between(start, end),
            DailyPrice.volume.is_not(None),
            DailyPrice.ticker.not_in([BENCHMARK, *MACRO_SERIES]),
        )
        .group_by(DailyPrice.ticker)
    ).all()
    best: dict[str, tuple[str, float]] = {}  # company root (PETR) -> (ticker, volume)
    for ticker, count, volume in rows:
        if count < MIN_PRESENCE * sessions or not volume:
            continue
        root = ticker[:4]
        if root not in best or float(volume) > best[root][1]:
            best[root] = (ticker, float(volume))
    ranked = sorted(best.values(), key=lambda tv: -tv[1])
    chosen = dict(ranked[:TOP_SHARES])
    for ticker in COVERED:
        if ticker not in chosen:
            volume = next((v for t, v in ranked if t == ticker), 0.0)
            # The least traded one makes room, so the network keeps its size.
            if len(chosen) >= TOP_SHARES:
                weakest = min((t for t in chosen if t not in COVERED), key=chosen.__getitem__)
                del chosen[weakest]
            chosen[ticker] = volume
    return chosen


def returns_matrix(db: Session, codes: list[str], sessions: list[date]) -> np.ndarray:
    """Log returns between consecutive B3 sessions (rows) per code (columns); NaN = no data."""
    index = {d: i for i, d in enumerate(sessions)}
    closes = np.full((len(sessions), len(codes)), np.nan)
    column = {c: j for j, c in enumerate(codes)}
    for ticker, day, close in db.execute(
        select(DailyPrice.ticker, DailyPrice.trade_date, DailyPrice.close).where(
            DailyPrice.ticker.in_(codes), DailyPrice.trade_date.between(sessions[0], sessions[-1])
        )
    ):
        if day in index:
            closes[index[day], column[ticker]] = float(close)
    with np.errstate(divide="ignore", invalid="ignore"):
        returns = np.log(closes[1:] / closes[:-1])
    returns[~np.isfinite(returns)] = np.nan
    returns[np.abs(returns) > np.log1p(MAX_DAILY_MOVE)] = np.nan
    return returns


def market_network(db: Session) -> MarketNetwork | None:
    """The network for the last session, or None without a year of prices."""
    sessions = window_sessions(db)
    if len(sessions) < WINDOW_SESSIONS // 2:
        return None
    end = sessions[-1]
    with _lock:
        if end in _cache:
            return _cache[end]

    shares = pick_shares(db, sessions[1], end, len(sessions) - 1)
    codes = [*sorted(shares, key=lambda t: -shares[t]), BENCHMARK, BRENT, USDBRL, IRON_ORE]
    returns = returns_matrix(db, codes, sessions)
    # A macro series with no data yet (sync failed) leaves rather than sits unlinked.
    keep = [j for j in range(len(codes)) if np.count_nonzero(~np.isnan(returns[:, j])) > 0]
    codes = [codes[j] for j in keep]
    returns = returns[:, keep]

    kinds = (
        {c: "stock" for c in shares} | {BENCHMARK: "index"} | dict.fromkeys(MACRO_SERIES, "macro")
    )
    result = MarketNetwork(
        start=sessions[1],
        end=end,
        sessions=len(sessions) - 1,
        kinds={c: kinds[c] for c in codes},
        volume={c: shares[c] for c in codes if c in shares},
        network=build_network(codes, returns),
    )
    with _lock:
        _cache.clear()  # only the latest session is ever asked for
        _cache[end] = result
    return result
