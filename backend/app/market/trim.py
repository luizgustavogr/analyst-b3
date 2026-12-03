"""Trims dados-b3 responses to what an answer needs.

The raw responses are large (multiplos: ~30,000 characters, the whole history
since 2010); every character sent to the LLM costs tokens on every agent step.
These functions keep the current figures and a short recent history. Pure
functions: tested with response samples, no network.
"""

from typing import Any

KINDS = ("cotacao", "multiplos", "dividendos")


def _round(value: Any, digits: int = 4) -> Any:
    return round(value, digits) if isinstance(value, float) else value


def trim_prices(raw: dict[str, Any], keep: int = 10) -> dict[str, Any]:
    rows = raw.get("linhas") or []
    columns = raw.get("colunas") or ["data", "fechamento"]
    close = columns.index("fechamento")
    date = columns.index("data")
    if not rows:
        return {"sem_dados": True}
    first, last = rows[0], rows[-1]
    return {
        "ultimo_fechamento": last[close],
        "data": last[date],
        "variacao_no_periodo_pct": _round((last[close] / first[close] - 1) * 100, 2),
        "periodo": f"{first[date]} a {last[date]} ({len(rows)} pregões)",
        "ultimos_fechamentos": [[r[date], r[close]] for r in rows[-keep:]],
        "ajustado_por_eventos": raw.get("ajustado", False),
    }


def trim_multiples(raw: dict[str, Any]) -> dict[str, Any]:
    valuation = raw.get("valuation") or {}
    quarter = (raw.get("trimestrais") or [{}])[-1]
    year = (raw.get("anuais") or [{}])[-1]
    atypical = raw.get("aviso_lucro_atipico") or {}
    return {
        "preco": valuation.get("preco"),
        "data_preco": valuation.get("data_preco"),
        "pl_12m": _round(quarter.get("pl_ttm"), 2),
        "lpa_12m": _round(quarter.get("lpa_ttm"), 4),
        "pvp": _round(quarter.get("pvp"), 2),
        "base_12m": f"{quarter.get('trimestre')}T{str(quarter.get('ano', ''))[-2:]}",
        "pl_exercicio": _round(year.get("pl"), 2),
        "ev_ebitda_exercicio": _round(year.get("ev_ebitda"), 2),
        "exercicio": year.get("ano"),
        "valor_de_mercado": valuation.get("valor_de_mercado") or valuation.get("market_cap"),
        "divida_liquida": valuation.get("divida_liquida"),
        "lucro_atipico_12m": (atypical.get("doze_meses") or {}).get("lucro_salto_atipico"),
    }


def trim_dividends(raw: dict[str, Any], years: int = 3, payments: int = 5) -> dict[str, Any]:
    dy = raw.get("dividend_yield_12m") or {}
    yearly = raw.get("resumo_anual") or []
    recent = raw.get("proventos") or []  # newest first
    return {
        "dividend_yield_12m_pct": _round((dy.get("valor") or 0) * 100, 2) if dy else None,
        "proventos_12m_por_acao": _round(dy.get("proventos_12m")),
        "preco_base": dy.get("preco"),
        "data_preco": dy.get("data_preco"),
        "por_ano": [
            {"ano": y["ano"], "total_por_acao": _round(y.get("total")), "pagamentos": y.get("n")}
            for y in yearly[-years:]
        ],
        "ultimos_pagamentos": [
            {
                "tipo": p.get("tipo"),
                "valor_por_acao": _round(p.get("valor")),
                "data_com": p.get("data_com"),
                "data_pagamento": p.get("data_pagamento"),
            }
            for p in recent[:payments]
        ],
    }


TRIMMERS = {"cotacao": trim_prices, "multiplos": trim_multiples, "dividendos": trim_dividends}
