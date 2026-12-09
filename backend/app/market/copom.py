"""Copom meetings from Banco Central do Brasil's site API. Free, no key.

Each meeting ends with a statement of the Selic decision, released after B3's
close (around 6:30 p.m.): the market reacts on the next session, so a meeting's
day 0 is the first session after its date (app/events/detect.py).
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

COPOM_URL = "https://www.bcb.gov.br/api/servico/sitebcb/copom/comunicados"
HOST = "www.bcb.gov.br"
# About eight meetings a year: enough for the price history the events need.
MEETINGS_PER_REQUEST = 40


@dataclass(frozen=True)
class Meeting:
    number: int
    day: date  # the meeting's last day, when the statement comes out
    title: str  # e.g. "Copom reduz a taxa Selic para 14,00% a.a."


def parse_meetings(payload: dict) -> Iterator[Meeting]:
    """{"conteudo": [{"nro_reuniao": 282, "dataReferencia": "2026-11-04",
    "titulo": "282ª reunião - Copom mantém a taxa Selic em 13,75% a.a."}, ...]}"""
    for row in payload.get("conteudo") or []:
        try:
            number = int(row["nro_reuniao"])
            day = date.fromisoformat(str(row["dataReferencia"])[:10])
        except (KeyError, TypeError, ValueError):
            continue
        # Drop the "282ª reunião - " prefix and doubled spaces.
        title = re.sub(r"^\s*\d+\S*\s+reuni[aã]o\s*-\s*", "", str(row.get("titulo") or ""))
        yield Meeting(number, day, " ".join(title.split()) or f"{number}ª reunião do Copom")


def copom_params() -> dict[str, int]:
    return {"quantidade": MEETINGS_PER_REQUEST}
