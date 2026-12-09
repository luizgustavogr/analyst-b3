"""Daily macro series for the market network: Brent oil and the dollar. Free, no key.

- BRENT: Europe Brent spot price (US$/barrel) from the U.S. Energy Information
  Administration (public domain), served as CSV by FRED (series DCOILBRENTEU).
- USDBRL: the dollar's PTAX selling rate from Banco Central do Brasil (SGS series 1).
  PTAX is fixed around 1 p.m., not at B3's close: same-day moves after it fall on
  the next day, which weakens its correlation with shares a little.

Iron ore is missing on purpose: its only free series is monthly (IMF), and a
monthly series can't be correlated with daily returns.
"""

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import httpx

BRENT = "BRENT"
USDBRL = "USDBRL"
MACRO_SERIES = (BRENT, USDBRL)

BRENT_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU"
SGS_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados"
HOSTS = {"fred.stlouisfed.org", "api.bcb.gov.br", "www.bcb.gov.br"}  # www: Copom


@dataclass(frozen=True)
class Point:
    series: str
    day: date
    value: Decimal


def parse_brent(text: str) -> Iterator[Point]:
    """FRED's CSV: a header, then 'YYYY-MM-DD,value'; holidays come as '' or '.'."""
    rows = csv.reader(io.StringIO(text))
    next(rows, None)
    for row in rows:
        if len(row) != 2:
            continue
        try:
            value = Decimal(row[1])
        except InvalidOperation:
            continue
        if value > 0:
            yield Point(BRENT, date.fromisoformat(row[0]), value)


def parse_ptax(rows: list[dict[str, str]]) -> Iterator[Point]:
    """SGS's JSON: [{"data": "dd/mm/yyyy", "valor": "5.6706"}, ...]."""
    for row in rows:
        try:
            value = Decimal(row["valor"])
            day = datetime.strptime(row["data"], "%d/%m/%Y").date()
        except (KeyError, ValueError, InvalidOperation):
            continue
        yield Point(USDBRL, day, value)


def ptax_params(start: date, end: date) -> dict[str, str]:
    # SGS answers at most 10 years of a daily series per request.
    return {"formato": "json", "dataInicial": f"{start:%d/%m/%Y}", "dataFinal": f"{end:%d/%m/%Y}"}


def _only_sources(request: httpx.Request) -> None:
    if request.url.scheme != "https" or request.url.host not in HOSTS:
        raise ValueError(f"not a macro-series URL: {request.url}")


def macro_client(timeout_seconds: float) -> httpx.Client:
    return httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=True,
        # The library's own User-Agent: FRED stalls some custom ones until timeout.
        event_hooks={"request": [_only_sources]},
    )
