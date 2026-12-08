"""app/impact/study.py, app/market/cotahist.py and payout parsing: pure functions."""

import random
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.impact.query import parse_period, select_events
from app.impact.service import EventDocument, EventImpact
from app.impact.study import (
    ESTIMATION_GAP,
    ESTIMATION_SESSIONS,
    EventStudy,
    Flag,
    Series,
    returns_with_payouts,
    study_event,
)
from app.market.cotahist import Quote, daily_url, parse_cotahist
from app.workers.prices import payout_rows, share_class


def sessions(n: int, start: date = date(2025, 1, 2)) -> list[date]:
    """n weekdays from `start`."""
    out, day = [], start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


def market_and_stock(n: int, shock_at: int | None = None, shock: float = 0.0, seed: int = 7):
    """Returns where stock = 0.0002 + 1.2 * market + noise, plus `shock` on day `shock_at`."""
    rng = random.Random(seed)
    market = [rng.gauss(0.0005, 0.012) for _ in range(n)]
    stock = [0.0002 + 1.2 * m + rng.gauss(0, 0.008) for m in market]
    if shock_at is not None:
        stock[shock_at] += shock
    return sessions(n), stock, market


# ------------------------------------------------------------------ returns


def test_payout_is_added_back_on_the_first_session_after_the_record_date():
    days = [date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4)]
    stock = Series(days, [10.0, 10.0, 9.0])  # drops by exactly the payout on the 4th
    market = Series(days, [100.0, 100.0, 100.0])

    dates, r, rm = returns_with_payouts(stock, market, {date(2026, 3, 3): 1.0})

    assert dates == days[1:]
    assert r == [0.0, pytest.approx(0.0)]  # (9 + 1) / 10 - 1: no fall left
    assert rm == [0.0, 0.0]


def test_a_record_date_on_a_holiday_goes_ex_on_the_next_session():
    days = [date(2026, 4, 2), date(2026, 4, 6)]  # Good Friday (the 3rd) in between
    dates, r, _ = returns_with_payouts(
        Series(days, [10.0, 9.5]), Series(days, [1.0, 1.0]), {date(2026, 4, 3): 0.5}
    )
    assert r == [pytest.approx(0.0)]


def test_only_sessions_where_both_traded_are_used():
    days = sessions(4)
    stock = Series([days[0], days[1], days[3]], [10.0, 11.0, 12.1])
    market = Series(days, [1.0, 1.0, 1.0, 1.0])
    dates, r, _ = returns_with_payouts(stock, market, {})
    assert dates == [days[1], days[3]]
    assert r == [pytest.approx(0.1), pytest.approx(0.1)]


# ------------------------------------------------------------------ study


def test_a_shock_on_day_zero_is_significant_and_the_market_is_discounted():
    n, at = 200, 180
    dates, stock, market = market_and_stock(n, shock_at=at, shock=0.06)

    result = study_event(dates[at], dates, stock, market)

    assert result is not None
    assert result.day_zero == dates[at]
    assert result.beta == pytest.approx(1.2, abs=0.1)
    assert result.car == pytest.approx(0.06, abs=0.03)
    assert result.z > 2 and result.significant
    assert result.estimation_sessions == ESTIMATION_SESSIONS
    assert result.window_sessions == 3
    assert [p.offset for p in result.path] == list(range(-5, 11))
    assert result.flags == []


def test_an_ordinary_day_is_not_significant():
    dates, stock, market = market_and_stock(200)
    result = study_event(dates[150], dates, stock, market)
    assert result is not None and not result.significant


def test_an_event_on_a_weekend_starts_on_the_next_session():
    dates, stock, market = market_and_stock(200)
    saturday = next(
        d for d in (dates[150] + timedelta(days=i) for i in range(7)) if d.weekday() == 5
    )
    result = study_event(saturday, dates, stock, market)
    assert result is not None and result.day_zero.weekday() == 0


def test_without_enough_history_there_is_no_result():
    dates, stock, market = market_and_stock(200)
    # Day 0 at index 60: the estimation window would end at 60 - 1 - 10 = 49 returns.
    assert study_event(dates[60], dates, stock, market) is None
    assert study_event(dates[-1] + timedelta(days=5), dates, stock, market) is None


def test_estimation_ends_before_the_gap():
    dates, stock, market = market_and_stock(200)
    # A huge (non-split) move right before the window must not leak into the fit.
    at = 180
    stock[at - 2 - ESTIMATION_GAP] += 0.15  # last estimation session
    with_move = study_event(dates[at], dates, stock, market)
    stock[at - 2 - ESTIMATION_GAP] -= 0.15
    stock[at - 2] += 0.15  # inside the gap: not used
    in_gap = study_event(dates[at], dates, stock, market)
    assert with_move.sigma > in_gap.sigma


def test_last_session_event_is_partial():
    dates, stock, market = market_and_stock(200)
    result = study_event(dates[-1], dates, stock, market)
    assert result is not None
    assert result.window_sessions == 2  # day -1 and day 0
    assert Flag.PARTIAL_WINDOW in result.flags


def test_a_split_in_the_window_is_flagged_and_splits_in_estimation_are_skipped():
    dates, stock, market = market_and_stock(200)
    stock[100] = -0.5  # a 2-for-1 split in the estimation window
    stock[180] = -0.5  # and another on day 0
    result = study_event(dates[180], dates, stock, market)
    assert result is not None
    assert result.estimation_sessions == ESTIMATION_SESSIONS - 1
    assert Flag.CORPORATE_ACTION in result.flags


# ------------------------------------------------------------------ COTAHIST


def cotahist_line(
    ticker: str,
    day: str,
    close_cents: int,
    market: str = "010",
    factor: int = 1,
    bdi: str = "02",
    spec: str = "ON      NM",
    volume_cents: int = 10_000_000,
) -> str:
    """A quote line in B3's layout: 245 characters, fields at their 1-based columns."""
    line = [" "] * 245

    def put(start: int, value: str) -> None:
        line[start - 1 : start - 1 + len(value)] = value

    put(1, "01")
    put(3, day)
    put(11, bdi)
    put(13, ticker.ljust(12))
    put(25, market)
    put(40, spec.ljust(10))
    put(109, str(close_cents).zfill(13))
    put(171, str(volume_cents).zfill(18))
    put(211, str(factor).zfill(7))
    return "".join(line)


def test_parse_cotahist_keeps_wanted_tickers_on_the_cash_market():
    lines = [
        "00COTAHIST.2026BOVESPA 20261204" + " " * 214,  # header
        cotahist_line("PETR4", "20261204", 4178),
        cotahist_line("PETR4", "20261204", 120, market="070"),  # an option, not the share
        cotahist_line("MGLU3", "20261204", 1000),  # not in scope
        cotahist_line("BOVA11", "20261204", 16755),
        cotahist_line("XPTO3", "20261204", 25000, factor=1000),  # quoted per thousand
        "99COTAHIST.2026BOVESPA 20261204" + " " * 214,  # trailer
    ]
    quotes = list(parse_cotahist(lines, {"PETR4", "BOVA11", "XPTO3"}))
    volume = Decimal("100000")  # the line builder's default, R$
    assert quotes == [
        Quote("PETR4", date(2026, 12, 4), Decimal("41.78"), volume),
        Quote("BOVA11", date(2026, 12, 4), Decimal("167.55"), volume),
        Quote("XPTO3", date(2026, 12, 4), Decimal("0.25"), volume),
    ]


def test_daily_url():
    assert daily_url(date(2026, 1, 5)).endswith("/COTAHIST_D05012026.ZIP")


# ------------------------------------------------------------------ payouts


def test_payout_rows_keep_the_ticker_class_and_every_installment():
    raw = {
        "proventos": [
            {"tipo_acao": "PN", "tipo": "JCP", "valor": 0.2, "data_com": "2026-08-21"},
            {"tipo_acao": "ON", "tipo": "JCP", "valor": 0.3, "data_com": "2026-08-21"},
            # Same value, same record date: installments 1 and 2, both real.
            {"tipo_acao": "PN", "tipo": "DIVIDENDO", "valor": 0.4, "data_com": "2025-12-19"},
            {"tipo_acao": "PN", "tipo": "DIVIDENDO", "valor": 0.4, "data_com": "2025-12-19"},
            {"tipo_acao": "PN", "tipo": "DIVIDENDO", "valor": None, "data_com": "2025-01-01"},
        ],
        "restituicoes_de_capital": [{"valor": 1.5, "data_com": "2024-05-02"}],
    }
    rows = payout_rows(raw, "PETR4")
    assert [(r["record_date"], r["kind"], r["amount"]) for r in rows] == [
        (date(2026, 8, 21), "JCP", Decimal("0.2")),
        (date(2025, 12, 19), "DIVIDENDO", Decimal("0.4")),
        (date(2025, 12, 19), "DIVIDENDO", Decimal("0.4")),
        (date(2024, 5, 2), "RESTITUICAO", Decimal("1.5")),
    ]


@pytest.mark.parametrize(
    ("ticker", "cls"), [("PETR3", "ON"), ("ITUB4", "PN"), ("TAEE11", "UNT"), ("XPTO9", None)]
)
def test_share_class(ticker, cls):
    assert share_class(ticker) == cls


# ------------------------------------------------------------------ agent filters


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-03-31", (date(2026, 3, 26), date(2026, 4, 5))),
        ("31/03/2026", (date(2026, 3, 26), date(2026, 4, 5))),
        ("03/2026", (date(2026, 3, 1), date(2026, 3, 31))),
        ("2026-12", (date(2026, 12, 1), date(2026, 12, 31))),
        ("2025", (date(2025, 1, 1), date(2025, 12, 31))),
        ("13/2026", None),
        ("março", None),
    ],
)
def test_parse_period(text, expected):
    assert parse_period(text) == expected


def test_select_events_by_period_subject_and_significance():
    def event(day: date, title: str, significant: bool | None) -> EventImpact:
        study = None
        if significant is not None:
            study = EventStudy(
                event_date=day,
                day_zero=day,
                car=0.05,
                z=3.0 if significant else 0.5,
                significant=significant,
                window_sessions=3,
                alpha=0,
                beta=1,
                sigma=0.01,
                estimation_sessions=120,
                path=[],
            )
        return EventImpact(day, [EventDocument(1, "Fato Relevante", title)], study)

    events = [
        event(date(2026, 5, 12), "Modificação de Projeções", True),
        event(date(2026, 2, 5), "Bloqueio de recursos por autoridades", False),
        event(date(2025, 2, 5), "Bloqueio de recursos", None),
    ]
    assert select_events(events, subject="bloqueio") == events[1:]
    assert select_events(events, subject="projecoes") == events[:1]  # accents ignored
    assert select_events(events, period=parse_period("2026")) == events[:2]
    assert select_events(events, only_significant=True) == events[:1]
    assert select_events(events, limit=1) == events[:1]
