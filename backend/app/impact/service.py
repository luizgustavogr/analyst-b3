"""How the price reacted to each material fact and earnings release of a company.

Loads what app/impact/study.py needs from our tables (filings, COTAHIST closes,
payouts) and adds the flags that need more than one event or the payout
history. Computed on request: a company has ~150 events and ~600 sessions,
which takes milliseconds, so there is nothing to keep in sync.
"""

from bisect import bisect_left
from dataclasses import dataclass, field, replace
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cvm.scope import COMPANIES, IMPACT_DOC_TYPES
from app.db.models import Company, DailyPrice, Document, Payout
from app.impact.study import (
    EventStudy,
    Flag,
    Series,
    estimation_start,
    returns_with_payouts,
    study_event,
)
from app.market.cotahist import BENCHMARK


@dataclass(frozen=True)
class EventDocument:
    id: int
    doc_type: str
    title: str | None


@dataclass(frozen=True)
class EventImpact:
    """One company-day: every filing delivered that day is one event."""

    delivered_on: date
    documents: list[EventDocument]
    study: EventStudy | None  # None: not enough price history around it


@dataclass(frozen=True)
class CompanyImpact:
    ticker: str
    name: str
    benchmark: str
    prices_through: date | None  # last session with a close
    payouts_adjusted: bool  # False when there is no payout data (dados-b3 off)
    events: list[EventImpact] = field(default_factory=list)  # newest first


def company_of(ticker: str) -> str | None:
    """CVM code of the company a scoped ticker belongs to."""
    return next((code for code, c in COMPANIES.items() if ticker in c.tickers), None)


def _series(db: Session, ticker: str) -> Series:
    rows = db.execute(
        select(DailyPrice.trade_date, DailyPrice.close)
        .where(DailyPrice.ticker == ticker)
        .order_by(DailyPrice.trade_date)
    ).all()
    return Series([r.trade_date for r in rows], [float(r.close) for r in rows])


def _payouts(db: Session, ticker: str) -> dict[date, float]:
    totals: dict[date, float] = {}
    for record_date, amount in db.execute(
        select(Payout.record_date, Payout.amount).where(Payout.ticker == ticker)
    ):
        totals[record_date] = totals.get(record_date, 0.0) + float(amount)
    return totals


def _events(db: Session, cvm_code: str) -> list[tuple[date, list[EventDocument]]]:
    rows = db.execute(
        select(Document.id, Document.doc_type, Document.title, Document.delivered_on)
        .join(Company, Company.id == Document.company_id)
        .where(
            Company.cvm_code == cvm_code,
            Document.is_latest,
            Document.doc_type.in_(IMPACT_DOC_TYPES),
            Document.delivered_on.is_not(None),
        )
        .order_by(Document.delivered_on.desc(), Document.id)
    ).all()
    by_day: dict[date, list[EventDocument]] = {}
    for r in rows:
        by_day.setdefault(r.delivered_on, []).append(EventDocument(r.id, r.doc_type, r.title))
    return list(by_day.items())


def company_impact(db: Session, ticker: str) -> CompanyImpact | None:
    """Every event of the ticker's company, newest first. None for an unknown ticker."""
    cvm_code = company_of(ticker)
    if cvm_code is None:
        return None
    name = db.scalar(select(Company.name).where(Company.cvm_code == cvm_code)) or ticker

    stock = _series(db, ticker)
    payouts = _payouts(db, ticker)
    dates, stock_returns, market_returns = returns_with_payouts(
        stock, _series(db, BENCHMARK), payouts
    )
    events = _events(db, cvm_code)
    # The provider's history may start late (e.g. dados-b3 knows ABEV3 only from
    # Dec 2025): payouts before its oldest record may be missing.
    known_since = min(payouts) if payouts else None
    day_zeros = sorted({bisect_left(dates, day) for day, _ in events})

    out: list[EventImpact] = []
    for delivered_on, documents in events:
        study = study_event(delivered_on, dates, stock_returns, market_returns)
        if study is not None:
            flags = list(study.flags)
            index = bisect_left(dates, delivered_on)
            if any(other != index and abs(other - index) <= 1 for other in day_zeros):
                flags.append(Flag.OVERLAPPING_EVENT)
            if not payouts:
                flags.append(Flag.PAYOUTS_NOT_ADJUSTED)
            else:
                start = estimation_start(delivered_on, dates) or (dates[0] if dates else None)
                if start is not None and known_since is not None and start < known_since:
                    flags.append(Flag.PAYOUTS_INCOMPLETE)
            study = replace(study, flags=flags)
        out.append(EventImpact(delivered_on, documents, study))

    return CompanyImpact(
        ticker=ticker,
        name=name,
        benchmark=BENCHMARK,
        prices_through=stock.dates[-1] if stock.dates else None,
        payouts_adjusted=bool(payouts),
        events=out,
    )
