"""B3's historical quotes (COTAHIST): official end-of-day prices, free, no key.

Files at https://bvmf.bmfbovespa.com.br/InstDados/SerHist/:
- COTAHIST_A<yyyy>.ZIP: a whole year (~90 MB zipped, every instrument traded);
  the current year's file is rewritten every evening.
- COTAHIST_D<ddmmyyyy>.ZIP: a single session.

Each is one fixed-width text file (245 characters per line, Latin-1), layout from
B3's "SeriesHistoricas_Layout.pdf". Prices are as traded: not adjusted for
payouts, splits or bonus shares.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import httpx

BASE_URL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist"
B3_HOST = "bvmf.bmfbovespa.com.br"

# Market benchmark for the market model: an ETF that tracks the Ibovespa. Indexes
# are not in COTAHIST; BOVA11 is, and it is the most traded Ibovespa ETF.
BENCHMARK = "BOVA11"

_QUOTE = "01"  # record type: a quote (00 = header, 99 = trailer)
_CASH_MARKET = "010"  # TPMERC "vista": shares traded for settlement, not options/futures
# CODBDI "02": shares in round lots (ON, PN, units). Leaves out ETFs (14), real
# estate funds (12), BDRs, odd lots and rights. Every such share is kept: the
# market network (app/network) picks the most traded ones.
ROUND_LOT = "02"
# ESPECI of a share: ON, PN (PNA, PNB...) or UNT. Round lots also carry a few
# instruments that are not shares (e.g. IBOV11, "IBO/", tied to the index).
SHARE_SPECS = ("ON", "PN", "UNT")


@dataclass(frozen=True)
class Quote:
    ticker: str
    trade_date: date
    close: Decimal  # R$ per share
    volume: Decimal | None = None  # R$ traded in the session (VOLTOT)


def annual_url(year: int) -> str:
    return f"{BASE_URL}/COTAHIST_A{year}.ZIP"


def daily_url(day: date) -> str:
    return f"{BASE_URL}/COTAHIST_D{day:%d%m%Y}.ZIP"


def _price(field: str, factor: int) -> Decimal:
    # 11 integer digits + 2 decimals, quoted per `factor` shares (FATCOT: 1 or 1000).
    return Decimal(int(field)) / 100 / factor


def parse_cotahist(
    lines: Iterable[str], tickers: set[str], round_lots: bool = False
) -> Iterator[Quote]:
    """Cash-market closes of `tickers` and, with `round_lots`, of every round-lot share."""
    for line in lines:
        # Positions below are B3's 1-based columns minus one.
        if line[0:2] != _QUOTE or line[24:27] != _CASH_MARKET:
            continue
        ticker = line[12:24].strip()
        if ticker not in tickers and not (
            round_lots and line[10:12] == ROUND_LOT and line[39:49].startswith(SHARE_SPECS)
        ):
            continue
        raw = line[2:10]
        factor = int(line[210:217]) or 1
        yield Quote(
            ticker=ticker,
            trade_date=date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8])),
            close=_price(line[108:121], factor),
            volume=Decimal(int(raw_volume)) / 100
            if (raw_volume := line[170:188]).strip()
            else None,
        )


def _only_b3(request: httpx.Request) -> None:
    # The URLs are built here, but a redirect could still point elsewhere.
    if request.url.scheme != "https" or request.url.host != B3_HOST:
        raise ValueError(f"not a B3 historical-series URL: {request.url}")


def b3_client(timeout_seconds: float) -> httpx.Client:
    return httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": "analista-b3/0.1 (B3 historical series)"},
        event_hooks={"request": [_only_b3]},
    )
