"""Macro events: what happened outside the companies, from three automatic sources.

- Copom: every meeting (app/market/copom.py). The statement comes out after B3's
  close, so prices can react from the next day on.
- Oil, dollar and iron ore shocks: sessions where Brent, the PTAX or Dalian's
  iron ore moved at least SHOCK_SIGMAS standard deviations of their previous
  SHOCK_LOOKBACK returns.
- News spikes: days when GDELT counted at least NEWS_SIGMAS standard deviations
  more articles about events in Brazil than in the previous NEWS_LOOKBACK days.

A shock or a spike often lasts a few days; candidates closer than MERGE_DAYS to
the previous one are a single event, dated on the largest. Pure functions.
"""

import math
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

SHOCK_SIGMAS = 3.0
SHOCK_LOOKBACK = 120  # returns behind each shock's standard deviation
NEWS_SIGMAS = 3.0
NEWS_LOOKBACK = 60  # days behind each spike's baseline
MIN_NEWS_BASELINE = 30  # fewer days read before it: no verdict
MERGE_DAYS = timedelta(days=5)


class Kind(StrEnum):
    COPOM = "copom"
    OIL = "oil"
    DOLLAR = "dollar"
    ORE = "ore"
    NEWS = "news"


@dataclass(frozen=True)
class MacroEvent:
    id: str  # stable: "copom-282", "oil-2026-03-09"
    kind: Kind
    day: date  # when it happened
    effective_on: date  # the first day prices can react; day 0 is the first session from it
    title: str
    size: float | None = None  # the shock's return, or the spike's z
    urls: tuple[str, ...] = ()  # most covered articles (news spikes)


def pct(value: float) -> str:
    return f"{value * 100:+.1f}%".replace(".", ",").replace("-", "−")


def copom_events(meetings: Iterable[tuple[int, date, str]]) -> list[MacroEvent]:
    return [
        MacroEvent(
            id=f"copom-{number}",
            kind=Kind.COPOM,
            day=day,
            effective_on=day + timedelta(days=1),
            title=f"Copom ({number}ª reunião): {title}",
        )
        for number, day, title in meetings
    ]


def _merge(candidates: list[tuple[date, float]]) -> list[tuple[date, float]]:
    """Runs of candidates closer than MERGE_DAYS become their largest |value|."""
    merged: list[list[tuple[date, float]]] = []
    for day, value in sorted(candidates):
        if merged and day - merged[-1][-1][0] <= MERGE_DAYS:
            merged[-1].append((day, value))
        else:
            merged.append([(day, value)])
    return [max(run, key=lambda dv: abs(dv[1])) for run in merged]


def shocks(closes: Sequence[tuple[date, float]], kind: Kind, name: str) -> list[MacroEvent]:
    """Sessions where a macro series moved far beyond its recent volatility."""
    days = [d for d, _ in closes]
    returns = [math.log(b / a) for (_, a), (_, b) in zip(closes, closes[1:], strict=False)]
    candidates = []
    for i in range(SHOCK_LOOKBACK, len(returns)):
        before = returns[i - SHOCK_LOOKBACK : i]
        sigma = statistics.stdev(before)
        if sigma > 0 and abs(returns[i] - statistics.fmean(before)) >= SHOCK_SIGMAS * sigma:
            candidates.append((days[i + 1], returns[i]))
    return [
        MacroEvent(
            id=f"{kind.value}-{day}",
            kind=kind,
            day=day,
            effective_on=day,
            title=f"{name} {pct(math.exp(r) - 1)} no dia",
            size=math.exp(r) - 1,
        )
        for day, r in _merge(candidates)
    ]


def news_spikes(days: Sequence[tuple[date, int, Sequence[str]]]) -> list[MacroEvent]:
    """(day, articles, top urls) of complete days, in order: the days far above normal."""
    urls = {d: tuple(u) for d, _, u in days}
    counts = {d: n for d, n, _ in days}
    candidates = []
    for day, articles, _ in days:
        before = [
            counts[d]
            for d in (day - timedelta(days=k) for k in range(1, NEWS_LOOKBACK + 1))
            if d in counts
        ]
        if len(before) < MIN_NEWS_BASELINE:
            continue
        sigma = statistics.stdev(before)
        z = (articles - statistics.fmean(before)) / sigma if sigma > 0 else 0.0
        if z >= NEWS_SIGMAS:
            candidates.append((day, z))
    return [
        MacroEvent(
            id=f"news-{day}",
            kind=Kind.NEWS,
            day=day,
            effective_on=day,
            title=f"Pico de notícias sobre o Brasil: {counts[day]} matérias "
            f"({z:.1f} desvios acima do normal)".replace(".", ","),
            size=z,
            urls=urls[day],
        )
        for day, z in _merge(candidates)
    ]
