"""How each asset reacted to a macro event: constant-mean event study.

A macro event can hit the whole market at once, and the market model of the
filings' study (app/impact/study.py) would subtract that very move. Here the
normal return is the asset's own mean over the estimation window, and the
abnormal return is how far it went from it: the event's total effect on the asset.

Same windows as the filings' study: CAR over [-1, +1] around day 0, mean and
standard deviation from ESTIMATION_SESSIONS returns ending ESTIMATION_GAP before,
z = CAR / (σ·√n), significant at |z| ≥ 2. Each asset on its own calendar (Brent
follows the U.S. one). Pure functions.
"""

import math
import statistics
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.impact.study import (
    CORPORATE_ACTION_RETURN,
    ESTIMATION_GAP,
    ESTIMATION_SESSIONS,
    EVENT_WINDOW,
    MIN_ESTIMATION_SESSIONS,
    SIGNIFICANCE_Z,
)


@dataclass(frozen=True)
class Reaction:
    car: float  # simple return terms: sum of abnormal log returns, as a % move
    z: float
    significant: bool
    sessions: int  # of the window, fewer while it is not over
    flags: tuple[str, ...] = ()  # "corporate_action", "partial_window"


def react(closes: Sequence[tuple[date, float]], effective_on: date) -> Reaction | None:
    """None without enough history before the event or without day 0 yet."""
    days = [d for d, _ in closes][1:]
    returns = [math.log(b / a) for (_, a), (_, b) in zip(closes, closes[1:], strict=False)]
    zero = bisect_left(days, effective_on)
    if zero >= len(days):
        return None
    first, last = zero + EVENT_WINDOW[0], zero + EVENT_WINDOW[1]
    end = first - ESTIMATION_GAP
    start = max(0, end - ESTIMATION_SESSIONS)
    estimation = [r for r in returns[start:end] if abs(r) < CORPORATE_ACTION_RETURN]
    if end <= 0 or len(estimation) < MIN_ESTIMATION_SESSIONS:
        return None
    mean, sigma = statistics.fmean(estimation), statistics.stdev(estimation)
    window = returns[first : last + 1]
    flags = []
    if any(abs(r) >= CORPORATE_ACTION_RETURN for r in window):
        flags.append("corporate_action")
    if len(window) < EVENT_WINDOW[1] - EVENT_WINDOW[0] + 1:
        flags.append("partial_window")
    car = sum(r - mean for r in window)
    z = car / (sigma * math.sqrt(len(window))) if sigma > 0 else 0.0
    return Reaction(
        car=round(math.exp(car) - 1, 6),
        z=round(z, 3),
        significant=abs(z) >= SIGNIFICANCE_Z,
        sessions=len(window),
        flags=tuple(flags),
    )
