"""Event study: did the price react to a filing more than the market explains?

Method from the group paper "Impacto de Eventos Exógenos sobre o Mercado
Financeiro" (CMAC03, UNIFEI 2026; code by Lucas Arouca, MIT license:
https://github.com/euarouca/Impacto-de-Eventos-Exogenos-sobre-o-Mercado-Financeiros),
reimplemented here with two changes:
- Market model instead of the paper code's constant mean: the expected return
  depends on the market's return that day (benchmark: BOVA11), so a filing on a
  day the whole market fell is not read as bad news for the company.
- Returns include cash payouts: on the ex date the price drops by about the
  payout, which is not a reaction to anything.

Day 0 is the first session on or after the filing reached CVM. CVM gives the
day, not the time: a filing after the close moves the price only on day +1, and
news sometimes leaks the day before. Hence the event window [-1, +1].

Pure functions (no database): app/impact/service.py loads the data.
"""

import math
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

EVENT_WINDOW = (-1, 1)  # sessions around day 0 summed into the CAR
PATH_WINDOW = (-5, 10)  # sessions shown day by day
ESTIMATION_SESSIONS = 120  # returns used to fit the market model...
ESTIMATION_GAP = 10  # ...ending this many sessions before the event window
MIN_ESTIMATION_SESSIONS = 60  # fewer usable returns: no result
SIGNIFICANCE_Z = 2.0  # |z| >= 2: about 5% two-sided, the paper's threshold
# A one-day move this large is most likely a split, a reverse split or a bonus
# issue (prices are not adjusted for them), not news.
CORPORATE_ACTION_RETURN = 0.20


class Flag(StrEnum):
    """Why a result deserves caution. Shown next to it, never hidden."""

    # A move above CORPORATE_ACTION_RETURN in the event window: probably a split.
    CORPORATE_ACTION = "corporate_action"
    # No payout data for the ticker (dados-b3 off): ex-dividend drops count as reaction.
    PAYOUTS_NOT_ADJUSTED = "payouts_not_adjusted"
    # The windows start before the oldest payout the provider knows of.
    PAYOUTS_INCOMPLETE = "payouts_incomplete"
    # Another event of the same company falls inside the event window.
    OVERLAPPING_EVENT = "overlapping_event"
    # The event window is not over yet: the CAR covers fewer sessions.
    PARTIAL_WINDOW = "partial_window"


@dataclass(frozen=True)
class Series:
    """A ticker's closes, one per session, oldest first."""

    dates: Sequence[date]
    closes: Sequence[float]


@dataclass(frozen=True)
class PathPoint:
    offset: int  # sessions from day 0
    session: date
    abnormal_return: float


@dataclass(frozen=True)
class EventStudy:
    event_date: date  # when the filing became public
    day_zero: date  # first session on or after it
    car: float  # cumulative abnormal return over the event window (0.031 = 3.1%)
    z: float  # car / (sigma * sqrt(sessions in the window))
    significant: bool
    window_sessions: int
    alpha: float
    beta: float
    sigma: float  # standard deviation of the model's daily residuals
    estimation_sessions: int
    path: list[PathPoint]
    flags: list[Flag] = field(default_factory=list)


def returns_with_payouts(
    stock: Series, market: Series, payouts: dict[date, float]
) -> tuple[list[date], list[float], list[float]]:
    """Daily simple returns of stock and market on the sessions both traded.

    A payout with record date ("data com") d goes ex on the first session after d,
    so it is added back to that session's price: r = (P_t + D) / P_{t-1} - 1.
    `payouts` maps record date -> total R$ per share.
    """
    market_close = dict(zip(market.dates, market.closes, strict=True))
    sessions = [
        (d, c, market_close[d])
        for d, c in zip(stock.dates, stock.closes, strict=True)
        if d in market_close
    ]
    record_dates = sorted(payouts)
    dates: list[date] = []
    stock_returns: list[float] = []
    market_returns: list[float] = []
    for (prev_day, prev_close, prev_market), (day, close, close_market) in zip(
        sessions, sessions[1:], strict=False
    ):
        # Record dates in [prev_day, day): this session is the first one ex.
        start = bisect_left(record_dates, prev_day)
        end = bisect_left(record_dates, day)
        paid = sum(payouts[d] for d in record_dates[start:end])
        dates.append(day)
        stock_returns.append((close + paid) / prev_close - 1)
        market_returns.append(close_market / prev_market - 1)
    return dates, stock_returns, market_returns


def _fit(stock: list[float], market: list[float]) -> tuple[float, float, float]:
    """OLS of stock on market returns: alpha, beta, residual standard deviation."""
    n = len(stock)
    mean_s = sum(stock) / n
    mean_m = sum(market) / n
    var_m = sum((m - mean_m) ** 2 for m in market)
    cov = sum((s - mean_s) * (m - mean_m) for s, m in zip(stock, market, strict=True))
    beta = cov / var_m if var_m else 0.0
    alpha = mean_s - beta * mean_m
    residuals = [s - alpha - beta * m for s, m in zip(stock, market, strict=True)]
    # Two parameters estimated: n - 2 degrees of freedom.
    sigma = math.sqrt(sum(e * e for e in residuals) / (n - 2))
    return alpha, beta, sigma


def study_event(
    event_date: date,
    dates: Sequence[date],
    stock_returns: Sequence[float],
    market_returns: Sequence[float],
) -> EventStudy | None:
    """The event's abnormal returns, or None without enough history or sessions.

    `dates` and the returns come from returns_with_payouts (oldest first).
    """
    day_zero = bisect_left(dates, event_date)
    if day_zero >= len(dates):
        return None  # no session on or after the event yet

    first, last = EVENT_WINDOW
    est_end = day_zero + first - ESTIMATION_GAP  # exclusive
    est_start = max(est_end - ESTIMATION_SESSIONS, 0)
    pairs = [
        (stock_returns[i], market_returns[i])
        for i in range(est_start, max(est_end, 0))
        # A split in the estimation window would inflate sigma and hide real reactions.
        if abs(stock_returns[i]) < CORPORATE_ACTION_RETURN
    ]
    if len(pairs) < MIN_ESTIMATION_SESSIONS:
        return None
    alpha, beta, sigma = _fit([s for s, _ in pairs], [m for _, m in pairs])
    if sigma == 0:
        return None

    def abnormal(i: int) -> float:
        return stock_returns[i] - alpha - beta * market_returns[i]

    window = [i for i in range(day_zero + first, day_zero + last + 1) if 0 <= i < len(dates)]
    car = sum(abnormal(i) for i in window)
    z = car / (sigma * math.sqrt(len(window)))

    flags: list[Flag] = []
    if day_zero + last >= len(dates):
        flags.append(Flag.PARTIAL_WINDOW)
    if any(abs(stock_returns[i]) >= CORPORATE_ACTION_RETURN for i in window):
        flags.append(Flag.CORPORATE_ACTION)

    low, high = PATH_WINDOW
    path = [
        PathPoint(offset=i - day_zero, session=dates[i], abnormal_return=abnormal(i))
        for i in range(max(day_zero + low, 0), min(day_zero + high + 1, len(dates)))
    ]
    return EventStudy(
        event_date=event_date,
        day_zero=dates[day_zero],
        car=car,
        z=z,
        significant=abs(z) >= SIGNIFICANCE_Z,
        window_sessions=len(window),
        alpha=alpha,
        beta=beta,
        sigma=sigma,
        estimation_sessions=len(pairs),
        path=path,
        flags=flags,
    )


def estimation_start(event_date: date, dates: Sequence[date]) -> date | None:
    """First session of the event's estimation window (None if before the data)."""
    day_zero = bisect_left(dates, event_date)
    start = day_zero + EVENT_WINDOW[0] - ESTIMATION_GAP - ESTIMATION_SESSIONS
    return dates[start] if 0 <= start < len(dates) else None
