"""Metrics layer: the company_metrics view reads statements through the account mapping
of each company's chart of accounts (industrial vs bank)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import (
    AccountMapping,
    Company,
    FinancialStatement,
    Metric,
    StatementLayout,
)

YEAR_END = date(2025, 12, 31)
FLOW_STATEMENTS = {"DRE", "DRA", "DFC_MD", "DFC_MI", "DVA"}


def company(db: Session, code: str, ticker: str, layout: StatementLayout) -> Company:
    c = Company(
        cvm_code=code, cnpj=code.zfill(14), name=ticker, tickers=[ticker], statement_layout=layout
    )
    db.add(c)
    db.flush()
    return c


def line(
    db: Session,
    c: Company,
    statement: str,
    account: str,
    value: int,
    *,
    start: date | None = None,
    end: date = YEAR_END,
    report: str = "DFP",
    reference: date = YEAR_END,
) -> None:
    if start is None and statement in FLOW_STATEMENTS:
        start = date(end.year, 1, 1)
    db.add(
        FinancialStatement(
            company_id=c.id,
            report_type=report,
            statement=statement,
            consolidated=True,
            reference_date=reference,
            period_start=start,
            period_end=end,
            account_code=account,
            account_name=account,
            value=Decimal(value),
        )
    )


def metrics(db: Session, ticker: str, end: date = YEAR_END) -> dict[str, Decimal]:
    db.commit()
    rows = db.execute(
        text(
            "SELECT metric, value FROM company_metrics "
            "WHERE ticker = :ticker AND period_end = :end AND consolidated"
        ),
        {"ticker": ticker, "end": end},
    )
    return dict(rows.all())


def test_same_metric_reads_different_accounts_per_layout(db: Session):
    petro = company(db, "9512", "PETR3", StatementLayout.INDUSTRIAL)
    itau = company(db, "19348", "ITUB3", StatementLayout.BANK)
    line(db, petro, "DRE", "3.09", 90)  # industrial: income from continuing operations
    line(db, petro, "DRE", "3.11", 100)  # industrial: net income
    line(db, itau, "DRE", "3.09", 50)  # bank: net income
    line(db, itau, "BPP", "2.03", 999)  # bank: financial liabilities, NOT equity
    line(db, itau, "BPP", "2.08", 200)  # bank: equity

    assert metrics(db, "PETR3")["lucro_liquido"] == 100
    itau_metrics = metrics(db, "ITUB3")
    assert itau_metrics["lucro_liquido"] == 50
    assert itau_metrics["patrimonio_liquido"] == 200


def test_metrics_that_mean_different_things_are_not_shared(db: Session):
    petro = company(db, "9512", "PETR3", StatementLayout.INDUSTRIAL)
    itau = company(db, "19348", "ITUB3", StatementLayout.BANK)
    line(db, petro, "DRE", "3.01", 500)
    line(db, itau, "DRE", "3.01", 380)

    assert set(metrics(db, "PETR3")) == {"receita_liquida"}
    assert set(metrics(db, "ITUB3")) == {"receita_intermediacao_financeira"}


def test_net_debt_combines_accounts_with_signs_in_both_definitions(db: Session):
    petro = company(db, "9512", "PETR3", StatementLayout.INDUSTRIAL)
    for account, value in {
        "2.01.04": 30,
        "2.01.04.01": 10,
        "2.01.04.02": 5,
        "2.01.04.03": 15,  # short term
        "2.02.01": 70,
        "2.02.01.01": 40,
        "2.02.01.02": 0,
        "2.02.01.03": 30,  # long term
    }.items():
        line(db, petro, "BPP", account, value)
    line(db, petro, "BPA", "1.01.01", 8)  # cash
    line(db, petro, "BPA", "1.01.02", 2)  # financial investments

    m = metrics(db, "PETR3")

    assert m["divida_bruta"] == 100
    assert m["divida_liquida"] == 90
    assert m["divida_bruta_sem_arrendamentos"] == 55
    assert m["divida_liquida_sem_arrendamentos"] == 45


def test_metric_missing_one_of_its_accounts_is_not_returned(db: Session):
    petro = company(db, "9512", "PETR3", StatementLayout.INDUSTRIAL)
    line(db, petro, "BPP", "2.01.04", 30)
    line(db, petro, "BPP", "2.02.01", 70)
    line(db, petro, "BPA", "1.01.01", 8)  # 1.01.02 (financial investments) missing

    m = metrics(db, "PETR3")

    assert m["divida_bruta"] == 100
    assert "divida_liquida" not in m  # would be wrong, so it is absent


def test_newest_filing_wins_for_a_restated_period(db: Session):
    petro = company(db, "9512", "PETR3", StatementLayout.INDUSTRIAL)
    # Year-end equity in the annual filing, then restated as the comparison
    # column of the next quarter's ITR.
    line(db, petro, "BPP", "2.03", 400, report="DFP", reference=YEAR_END)
    line(db, petro, "BPP", "2.03", 410, report="ITR", reference=date(2026, 3, 31))
    db.commit()

    row = db.execute(
        text(
            "SELECT value, source_report_types, source_reference_date FROM company_metrics "
            "WHERE metric = 'patrimonio_liquido' AND period_end = :end"
        ),
        {"end": YEAR_END},
    ).one()

    assert row.value == 410
    assert row.source_report_types == "ITR"
    assert row.source_reference_date == date(2026, 3, 31)


def test_months_tell_a_quarter_from_year_to_date(db: Session):
    petro = company(db, "9512", "PETR3", StatementLayout.INDUSTRIAL)
    june = date(2026, 6, 30)
    line(
        db,
        petro,
        "DRE",
        "3.01",
        120,
        start=date(2026, 4, 1),
        end=june,
        report="ITR",
        reference=june,
    )
    line(
        db,
        petro,
        "DRE",
        "3.01",
        230,
        start=date(2026, 1, 1),
        end=june,
        report="ITR",
        reference=june,
    )
    line(db, petro, "BPP", "2.03", 400, end=june, report="ITR", reference=june)
    db.commit()

    rows = db.execute(
        text(
            "SELECT metric, months, value FROM company_metrics "
            "WHERE period_end = :end ORDER BY metric, months"
        ),
        {"end": june},
    ).all()

    assert [tuple(r) for r in rows] == [
        ("patrimonio_liquido", None, 400),  # balance sheet: a point in time
        ("receita_liquida", 3, 120),  # 2Q26
        ("receita_liquida", 6, 230),  # 1H26
    ]


def test_catalog_is_consistent(db: Session):
    """Every metric has accounts, and they match its kind: a flow (a period) only from
    income/cash flow statements, a stock (a point in time) only from the balance sheet."""
    catalog = {m.name: m.kind for m in db.scalars(select(Metric))}
    mappings = db.scalars(select(AccountMapping)).all()

    assert catalog, "the migration should seed the metrics"
    assert set(catalog) == {m.metric for m in mappings}
    for mapping in mappings:
        expected = "flow" if mapping.statement in FLOW_STATEMENTS else "stock"
        assert catalog[mapping.metric] == expected, (mapping.metric, mapping.account_code)
