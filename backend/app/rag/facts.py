"""Exact figures for the question, from the company_metrics view (CVM's DFP/ITR).

They go to the LLM next to the passages, already formatted, so it quotes a
number instead of reading it out of a table or doing arithmetic. 4th-quarter
flows are derived (12M - 9M) by the view and say so.
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.rag.query import Period, QuestionScope


@dataclass(frozen=True)
class Fact:
    id: str  # "F1", "F2"... as cited by the LLM
    ticker: str
    metric: str
    description: str
    period_label: str
    value: Decimal
    value_text: str
    source: str
    derived: bool

    def prompt_line(self) -> str:
        note = " (valor calculado: 12M menos 9M)" if self.derived else ""
        return (
            f"[{self.id}] {self.ticker} | {self.metric}: {self.value_text}{note} "
            f"(valor exato em reais: {self.value:.0f}) | "
            f"período: {self.period_label} | fonte: {self.source} | {self.description}"
        )


def format_brl(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    amount = abs(value)
    for size, unit in ((Decimal(10) ** 9, "bilhões"), (Decimal(10) ** 6, "milhões")):
        if amount >= size:
            number = f"{amount / size:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return f"{sign}R$ {number} {unit}"
    return f"{sign}R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _period_label(start: date | None, end: date, months: int | None) -> str:
    if months is None:
        return f"posição em {end:%d/%m/%Y}"
    if months == 3:
        return (
            f"{(end.month - 1) // 3 + 1}T{end.year % 100:02d} ({start:%d/%m/%Y} a {end:%d/%m/%Y})"
        )
    if months == 12:
        return f"ano de {end.year}"
    return f"{months} meses até {end:%d/%m/%Y}"


def _period_end(db: Session, ticker: str, period: Period | None) -> date | None:
    """The period_end to look up; with no period in the question, the latest quarter."""
    if period is not None and period.kind != "latest":
        return period.end()
    return db.scalar(
        text(
            "SELECT max(period_end) FROM company_metrics "
            "WHERE ticker = :ticker AND (months = 3 OR months IS NULL)"
        ),
        {"ticker": ticker},
    )


def _company_facts(db: Session, scope: QuestionScope) -> list[Fact]:
    if not scope.ticker or not scope.metrics:
        return []
    period_end = _period_end(db, scope.ticker, scope.period)
    if period_end is None:
        return []
    # A quarter: the 3-month figure; a year: the 12-month one; balances: the position.
    months = 12 if scope.period is not None and scope.period.kind == "year" else 3
    rows = db.execute(
        text(
            """
            SELECT cm.metric, m.description, cm.period_start, cm.period_end, cm.months,
                   cm.value, cm.source_report_types, cm.source_reference_date, cm.is_derived
              FROM company_metrics cm
              JOIN metrics m ON m.name = cm.metric
             WHERE cm.ticker = :ticker AND cm.consolidated
               AND cm.metric = ANY(:metrics) AND cm.period_end = :period_end
               AND (cm.months = :months OR cm.months IS NULL)
            """
        ),
        {
            "ticker": scope.ticker,
            "metrics": list(scope.metrics),
            "period_end": period_end,
            "months": months,
        },
    ).all()
    order = {name: i for i, name in enumerate(scope.metrics)}
    rows = sorted(rows, key=lambda r: order[r.metric])
    return [
        Fact(
            id=f"F{i}",
            ticker=scope.ticker,
            metric=r.metric,
            description=r.description,
            period_label=_period_label(r.period_start, r.period_end, r.months),
            value=r.value,
            value_text=format_brl(r.value),
            source=(
                f"{r.source_report_types} da CVM, consolidado, "
                f"arquivo de referência {r.source_reference_date:%d/%m/%Y}"
            ),
            derived=r.is_derived,
        )
        for i, r in enumerate(rows, start=1)
    ]


def find_facts(db: Session, scope: QuestionScope) -> list[Fact]:
    """Facts for the company asked about, or for each company in a comparison."""
    tickers = scope.tickers if len(scope.tickers) > 1 else (scope.ticker,) if scope.ticker else ()
    facts = [
        fact for t in tickers for fact in _company_facts(db, replace(scope, ticker=t, tickers=(t,)))
    ]
    # Ids must stay unique across companies: they are what the LLM cites.
    return [replace(f, id=f"F{i}") for i, f in enumerate(facts, start=1)]
