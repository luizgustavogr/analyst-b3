"""Rule-based interpretation of questions (no LLM)."""

from datetime import date
from decimal import Decimal

import pytest

from app.rag.facts import _period_label, format_brl
from app.rag.query import Period, interpret


@pytest.mark.parametrize(
    "question, ticker",
    [
        ("Qual foi o lucro da Petrobras?", "PETR3"),
        ("PETR4 lucro", "PETR3"),  # either ticker maps to the company
        ("carteira de crédito do Itaú", "ITUB3"),  # accent
        ("ITUB4 inadimplência", "ITUB3"),
        ("Itau Unibanco resultado", "ITUB3"),
        ("A Vale anunciou recompra?", "VALE3"),
        ("receita da WEG", "WEGE3"),
        ("volume da ambev", "ABEV3"),
        ("Quanto vale a ação da Petrobras?", "PETR3"),  # "vale" the verb, not Vale
        ("vale a pena olhar o setor?", None),
        ("Compare Petrobras e Vale", None),  # two companies: no company filter
        ("Qual empresa lucrou mais?", None),
    ],
)
def test_company(question, ticker):
    assert interpret(question).ticker == ticker


@pytest.mark.parametrize(
    "question, period",
    [
        ("lucro no 4T25", Period("quarter", 2025, 4)),
        ("lucro no 4t25", Period("quarter", 2025, 4)),
        ("EBITDA no 1Q26", Period("quarter", 2026, 1)),
        ("resultado do 3T2025", Period("quarter", 2025, 3)),
        ("lucro no terceiro trimestre de 2025", Period("quarter", 2025, 3)),
        ("lucro no 3º trimestre de 2025", Period("quarter", 2025, 3)),
        ("margem no último trimestre", Period("latest")),
        ("resultado mais recente", Period("latest")),
        ("dividendos em 2025", Period("year", 2025)),
        ("a empresa tem dívida?", None),
    ],
)
def test_period(question, period):
    assert interpret(question).period == period


@pytest.mark.parametrize(
    "question, metrics",
    [
        ("lucro líquido no 4T25", ("lucro_liquido_controladores", "lucro_liquido")),
        ("lucro bruto no 4T25", ("lucro_bruto",)),  # not also "lucro"
        ("qual o lucro?", ("lucro_liquido_controladores",)),
        ("margem EBITDA da WEG", ()),  # EBITDA is not EBIT, and not in the catalog
        ("EBIT da Vale", ("ebit",)),
        ("dívida líquida da Vale", ("divida_liquida", "divida_liquida_sem_arrendamentos")),
        ("dívida líquida sem arrendamentos", ("divida_liquida_sem_arrendamentos",)),
        ("A Vale anunciou recompra?", ()),
    ],
)
def test_metrics(question, metrics):
    assert interpret(question).metrics == metrics


def test_period_end_dates():
    assert Period("quarter", 2025, 4).end() == date(2025, 12, 31)
    assert Period("quarter", 2026, 2).end() == date(2026, 6, 30)
    assert Period("quarter", 2026, 1).end() == date(2026, 3, 31)
    assert Period("year", 2025).end() == date(2025, 12, 31)
    assert Period("latest").end() is None


def test_brazilian_number_formatting():
    assert format_brl(Decimal("15563000000")) == "R$ 15,56 bilhões"
    assert format_brl(Decimal("-21048000000")) == "-R$ 21,05 bilhões"
    assert format_brl(Decimal("845300000")) == "R$ 845,30 milhões"
    assert format_brl(Decimal("1234.5")) == "R$ 1.234,50"


def test_period_labels():
    assert _period_label(date(2025, 10, 1), date(2025, 12, 31), 3) == (
        "4T25 (01/10/2025 a 31/12/2025)"
    )
    assert _period_label(date(2025, 1, 1), date(2025, 12, 31), 12) == "ano de 2025"
    assert _period_label(None, date(2025, 12, 31), None) == "posição em 31/12/2025"


TODAY = date(2026, 12, 3)


@pytest.mark.parametrize(
    "question, period",
    [
        ("patrimônio líquido do Itaú em junho de 2026", Period("quarter", 2026, 2)),
        ("dívida em dezembro de 2025", Period("quarter", 2025, 4)),
        ("caixa em março de 2026", Period("quarter", 2026, 1)),  # accent
        ("carteira em jun/26", Period("quarter", 2026, 2)),
        ("lucro no primeiro trimestre deste ano", Period("quarter", 2026, 1)),
        ("lucro no terceiro trimestre do ano passado", Period("quarter", 2025, 3)),
        ("receita do ano passado", Period("year", 2025)),
        ("lucro deste ano", Period("year", 2026)),
        ("lucro em maio", None),  # a month without a year is too vague
    ],
)
def test_months_and_relative_years(question, period):
    assert interpret(question, today=TODAY).period == period


@pytest.mark.parametrize(
    "question, tickers",
    [
        ("Quem lucrou mais em 2025, Petrobras ou Vale?", ("PETR3", "VALE3")),
        ("Compare o Itaú com a Ambev", ("ITUB3", "ABEV3")),  # order of mention
        ("PETR4 contra WEGE3", ("PETR3", "WEGE3")),
        ("Quanto vale a Petrobras?", ("PETR3",)),  # the verb doesn't add Vale
    ],
)
def test_every_company_named_is_kept_for_comparisons(question, tickers):
    scope = interpret(question)

    assert scope.tickers == tickers
    assert scope.ticker == (tickers[0] if len(tickers) == 1 else None)


# English questions: the interface can be in English, the rules read both languages.


@pytest.mark.parametrize(
    "question, period",
    [
        ("What was Petrobras' net income in 3Q26?", Period("quarter", 2026, 3)),
        ("Vale revenue in Q2 2026", Period("quarter", 2026, 2)),
        ("Itaú results for the third quarter of 2025", Period("quarter", 2025, 3)),
        ("WEG cash in the 1st quarter 2026", Period("quarter", 2026, 1)),
        ("Ambev debt in June 2026", Period("quarter", 2026, 2)),
        ("Petrobras profit in the last quarter", Period("latest")),
        ("Vale's most recent results", Period("latest")),
        ("Petrobras net income last year", Period("year", 2025)),
        ("Did Vale announce a buyback in 2026?", Period("year", 2026)),
    ],
)
def test_english_periods(question, period):
    assert interpret(question, today=date(2026, 12, 9)).period == period


@pytest.mark.parametrize(
    "question, metrics",
    [
        ("Petrobras net income", ("lucro_liquido_controladores", "lucro_liquido")),
        ("WEG gross profit", ("lucro_bruto",)),
        ("Ambev net revenue", ("receita_liquida",)),
        ("Vale net debt", ("divida_liquida", "divida_liquida_sem_arrendamentos")),
        ("Itaú total assets and equity", ("ativo_total", "patrimonio_liquido")),
    ],
)
def test_english_metrics(question, metrics):
    assert interpret(question).metrics == metrics


def test_english_companies():
    assert interpret("What is Itaú's loan book?").ticker == "ITUB3"
    assert interpret("Is Petrobras' P/E above Vale's?").tickers == ("PETR3", "VALE3")


def test_english_number_formatting():
    assert format_brl(Decimal("15563000000"), "en") == "R$15.56 billion"
    assert format_brl(Decimal("-845300000"), "en") == "-R$845.30 million"
    assert format_brl(Decimal("1234.5"), "en") == "R$1,234.50"


def test_english_period_labels():
    assert _period_label(date(2026, 7, 1), date(2026, 9, 30), 3, "en") == (
        "3Q26 (Jul 1, 2026 to Sep 30, 2026)"
    )
    assert _period_label(None, date(2025, 12, 31), None, "en") == "position on Dec 31, 2025"
    assert Period("quarter", 2026, 3).label_in("en") == "3Q26"
    assert Period("latest").label_in("en") == "latest"
    assert Period("quarter", 2026, 3).label == "3T26"
