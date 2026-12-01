"""CVM company registry (cad_cia_aberta.csv): name, CNPJ and sector of each listed company."""

import csv
import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.cvm.scope import normalize_cvm_code


@dataclass(frozen=True)
class RegisteredCompany:
    cvm_code: str
    cnpj: str  # digits only
    name: str
    sector: str | None


def parse_registry(lines: Iterable[str], cvm_codes: set[str]) -> dict[str, RegisteredCompany]:
    """Returns the companies in `cvm_codes`, keyed by CVM code.

    The file has one row per market a company trades in (BOLSA, BALCÃO...), with
    the same company data repeated, so the first row of each company is kept.
    """
    companies: dict[str, RegisteredCompany] = {}
    for row in csv.DictReader(lines, delimiter=";"):
        code = normalize_cvm_code(row["CD_CVM"])
        if code not in cvm_codes or code in companies:
            continue
        companies[code] = RegisteredCompany(
            cvm_code=code,
            cnpj=re.sub(r"\D", "", row["CNPJ_CIA"]),
            name=row["DENOM_SOCIAL"].strip(),
            sector=row["SETOR_ATIV"].strip() or None,
        )
    return companies
