"""Calculator and market-data trimming: pure functions, no network."""

import pytest

from app.agent.calculator import CalculatorError, calculate
from app.market.trim import trim_dividends, trim_multiples, trim_prices


@pytest.mark.parametrize(
    "expression, value",
    [
        ("1665222000 / 10860809000 * 100", pytest.approx(15.3324, abs=1e-4)),
        ("41,81 / 10,8949", pytest.approx(3.8376, abs=1e-4)),  # decimal commas
        ("(15.56 - 32.71) / 32.71 * 100", pytest.approx(-52.43, abs=1e-2)),
        ("-2 ** 2", -4.0),
    ],
)
def test_calculator_does_arithmetic(expression, value):
    assert calculate(expression) == value


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('ls')",  # names and calls never run
        "open('/etc/passwd')",
        "(1).__class__",
        "10 ** 100",  # absurd exponents refused
        "1 / 0",
        "x" * 300,
        "1e308 ** 2",  # float pow overflows (OverflowError)
        "1e308 * 10",  # float mul gives inf without raising
        "1e308 * 10 - 1e308 * 10",  # inf - inf = nan
    ],
)
def test_calculator_refuses_anything_but_arithmetic(expression):
    with pytest.raises(CalculatorError):
        calculate(expression)


def test_prices_keep_the_last_close_and_the_change():
    raw = {
        "colunas": ["data", "fechamento"],
        "linhas": [["2026-10-20", 40.0], ["2026-12-01", 41.79], ["2026-12-02", 42.0]],
        "ajustado": False,
    }

    out = trim_prices(raw)

    assert (out["ultimo_fechamento"], out["data"]) == (42.0, "2026-12-02")
    assert out["variacao_no_periodo_pct"] == 5.0
    assert out["periodo"] == "2026-10-20 a 2026-12-02 (3 pregões)"


def test_multiples_keep_the_latest_quarter_and_year_only():
    raw = {
        "valuation": {"preco": 41.81, "data_preco": "2026-12-02", "divida_liquida": 3.3e11},
        "trimestrais": [
            {"ano": 2011, "trimestre": 1, "pl_ttm": 9.0},
            {"ano": 2026, "trimestre": 3, "pl_ttm": 4.1257, "lpa_ttm": 10.8948647, "pvp": 1.1479},
        ],
        "anuais": [{"ano": 2025, "pl": 4.762, "ev_ebitda": 3.7295}],
        "aviso_lucro_atipico": {"doze_meses": {"lucro_salto_atipico": False}},
    }

    out = trim_multiples(raw)

    assert out["pl_12m"] == 4.13 and out["base_12m"] == "3T26"
    assert (out["pl_exercicio"], out["ev_ebitda_exercicio"], out["exercicio"]) == (4.76, 3.73, 2025)
    assert out["lucro_atipico_12m"] is False


def test_dividends_keep_yield_recent_years_and_payments():
    raw = {
        "dividend_yield_12m": {"valor": 0.087429, "proventos_12m": 3.655426, "preco": 41.81},
        "resumo_anual": [{"ano": y, "total": 1.0, "n": 2} for y in range(2020, 2027)],
        "proventos": [
            {"tipo": "JCP", "valor": 0.5, "data_com": f"2026-0{m}-01"} for m in range(9, 0, -1)
        ],
    }

    out = trim_dividends(raw)

    assert out["dividend_yield_12m_pct"] == 8.74
    assert [y["ano"] for y in out["por_ano"]] == [2024, 2025, 2026]
    assert len(out["ultimos_pagamentos"]) == 5
    assert out["ultimos_pagamentos"][0]["data_com"] == "2026-09-01"  # newest first
