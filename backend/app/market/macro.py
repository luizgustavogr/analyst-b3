"""Daily macro series for the market network: Brent, the dollar and iron ore. Free, no key.

- BRENT: Europe Brent spot price (US$/barrel) from the U.S. Energy Information
  Administration (public domain), served as CSV by FRED (series DCOILBRENTEU).
- USDBRL: the dollar's PTAX selling rate from Banco Central do Brasil (SGS series 1).
  PTAX is fixed around 1 p.m., not at B3's close: same-day moves after it fall on
  the next day, which weakens its correlation with shares a little.
- IRONORE: the main iron ore futures contract on the Dalian Commodity Exchange
  (CNY/tonne), the world's most traded iron ore price, served by Sina Finance (the
  same feed the akshare library reads; unofficial, so it fails on its own). It is a
  continuous series: when the main contract rolls (January, May, September) the
  price can step by a few percent. DCE's day session closes at 3 p.m. Beijing,
  4 a.m. in Brasília, so a day's close is known before B3 opens. Chinese holidays
  (Spring Festival, Golden Week) leave gaps, which the network skips.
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
IRON_ORE = "IRONORE"
MACRO_SERIES = (BRENT, USDBRL, IRON_ORE)

BRENT_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU"
SGS_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados"
ORE_URL = (
    "https://stock2.finance.sina.com.cn/futures/api/json.php/"
    "InnerFuturesNewService.getDailyKLine?symbol=I0"
)
HOSTS = {
    "fred.stlouisfed.org",
    "api.bcb.gov.br",
    "www.bcb.gov.br",  # Copom
    "stock2.finance.sina.com.cn",  # iron ore
}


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


def parse_ore(rows: list[dict[str, str]]) -> Iterator[Point]:
    """Sina's JSON: [{"d": "YYYY-MM-DD", "o": ..., "c": "643.000", "s": ...}, ...];
    "c" is the day session's close ("s" the settlement, an average of its last hour)."""
    for row in rows:
        try:
            value = Decimal(row["c"])
            day = date.fromisoformat(row["d"])
        except (KeyError, TypeError, ValueError, InvalidOperation):
            continue
        if value > 0:
            yield Point(IRON_ORE, day, value)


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
