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

from app.core.language import DEFAULT_LANGUAGE, Language, format_day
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


def format_brl(value: Decimal, language: Language = DEFAULT_LANGUAGE) -> str:
    """R$ 15,60 bilhões in Portuguese, R$15.60 billion in English."""
    sign = "-" if value < 0 else ""
    amount = abs(value)
    units = (
        ((Decimal(10) ** 9, "billion"), (Decimal(10) ** 6, "million"))
        if language == "en"
        else ((Decimal(10) ** 9, "bilhões"), (Decimal(10) ** 6, "milhões"))
    )
    currency = "R$" if language == "en" else "R$ "
    for size, unit in units:
        if amount >= size:
            return f"{sign}{currency}{_number(amount / size, language)} {unit}"
    return f"{sign}{currency}{_number(amount, language)}"


def _number(amount: Decimal, language: Language) -> str:
    text = f"{amount:,.2f}"
    return text if language == "en" else text.replace(",", "X").replace(".", ",").replace("X", ".")


def _period_label(
    start: date | None, end: date, months: int | None, language: Language = DEFAULT_LANGUAGE
) -> str:
    def day(d: date) -> str:
        return format_day(d, language)

    en = language == "en"
    if months is None:
        return f"position on {day(end)}" if en else f"posição em {day(end)}"
    if months == 3:
        quarter = f"{(end.month - 1) // 3 + 1}{'Q' if en else 'T'}{end.year % 100:02d}"
        return f"{quarter} ({day(start)} {'to' if en else 'a'} {day(end)})"
    if months == 12:
        return f"year {end.year}" if en else f"ano de {end.year}"
    return f"{months} months to {day(end)}" if en else f"{months} meses até {day(end)}"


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


def _company_facts(db: Session, scope: QuestionScope, language: Language) -> list[Fact]:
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
            period_label=_period_label(r.period_start, r.period_end, r.months, language),
            value=r.value,
            value_text=format_brl(r.value, language),
            source=(
                f"CVM {r.source_report_types}, consolidated, "
                f"reference file {format_day(r.source_reference_date, language)}"
                if language == "en"
                else f"{r.source_report_types} da CVM, consolidado, "
                f"arquivo de referência {format_day(r.source_reference_date, language)}"
            ),
            derived=r.is_derived,
        )
        for i, r in enumerate(rows, start=1)
    ]


def find_facts(
    db: Session, scope: QuestionScope, language: Language = DEFAULT_LANGUAGE
) -> list[Fact]:
    """Facts for the company asked about, or for each company in a comparison, with
    values and labels written in `language`."""
    tickers = scope.tickers if len(scope.tickers) > 1 else (scope.ticker,) if scope.ticker else ()
    facts = [
        fact
        for t in tickers
        for fact in _company_facts(db, replace(scope, ticker=t, tickers=(t,)), language)
    ]
    # Ids must stay unique across companies: they are what the LLM cites.
    return [replace(f, id=f"F{i}") for i, f in enumerate(facts, start=1)]
