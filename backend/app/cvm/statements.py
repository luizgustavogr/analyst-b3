"""Structured financial statements from DFP (annual) and ITR (quarterly) filings.

Each yearly ZIP holds one CSV per statement and scope, e.g.
itr_cia_aberta_DRE_con_2026.csv (consolidated income statement), with one
row per account line and period.
"""

import csv
from collections.abc import Iterable, Iterator
from datetime import date
from decimal import Decimal
from typing import Any

from app.cvm.scope import normalize_cvm_code

# CVM reports some companies in thousands; values are stored in currency units.
_SCALE = {"UNIDADE": Decimal(1), "MIL": Decimal(1000)}
_CURRENCY = {"REAL": "BRL"}
_CENTS = Decimal("0.01")


def member_name(report_type: str, statement: str, consolidated: bool, year: int) -> str:
    scope = "con" if consolidated else "ind"
    return f"{report_type.lower()}_cia_aberta_{statement}_{scope}_{year}.csv"


def parse_statement(
    lines: Iterable[str],
    *,
    report_type: str,
    statement: str,
    consolidated: bool,
    cvm_codes: set[str],
) -> Iterator[dict[str, Any]]:
    """Yields rows shaped like `financial_statements`, with `cvm_code` instead of company_id."""
    for row in csv.DictReader(lines, delimiter=";"):
        code = normalize_cvm_code(row["CD_CVM"])
        if code not in cvm_codes:
            continue
        scale = _SCALE.get(row["ESCALA_MOEDA"])
        currency = _CURRENCY.get(row["MOEDA"])
        if scale is None or currency is None:
            # Fail loudly: silently storing a value 1000x off is worse than not loading it.
            raise ValueError(f"unknown scale/currency {row['ESCALA_MOEDA']!r}/{row['MOEDA']!r}")
        start = row.get("DT_INI_EXERC")  # absent for the balance sheet (a point in time)
        yield {
            "cvm_code": code,
            "report_type": report_type,
            "statement": statement,
            "consolidated": consolidated,
            "reference_date": date.fromisoformat(row["DT_REFER"]),
            "version": int(row["VERSAO"]),
            "period_start": date.fromisoformat(start) if start else None,
            "period_end": date.fromisoformat(row["DT_FIM_EXERC"]),
            "account_code": row["CD_CONTA"],
            "account_name": row["DS_CONTA"],
            "value": (Decimal(row["VL_CONTA"]) * scale).quantize(_CENTS),
            "currency": currency,
        }
