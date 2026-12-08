"""GET /impact/{ticker} and the price sync, on a real Postgres (B3 and dados-b3 faked)."""

import io
import random
import zipfile
from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Company, DailyPrice, Document, MarketCache, Payout
from app.main import app
from app.market.cotahist import BENCHMARK, annual_url, daily_url
from app.workers import prices
from tests.test_impact_study import cotahist_line, sessions

client = TestClient(app)


def add_company(db: Session) -> Company:
    petro = Company(
        cvm_code="9512", cnpj="33000167000101", name="PETROBRAS", tickers=["PETR3", "PETR4"]
    )
    db.add(petro)
    db.flush()
    return petro


def add_filing(db: Session, company: Company, source_id: str, doc_type: str, delivered: date):
    db.add(
        Document(
            company_id=company.id,
            source="ipe",
            source_id=source_id,
            doc_type=doc_type,
            title=f"{doc_type} {source_id}",
            reference_date=delivered,
            delivered_on=delivered,
            source_url=f"https://www.rad.cvm.gov.br/{source_id}",
        )
    )


def add_prices(db: Session, days: list[date], shock_at: int, shock: float) -> None:
    """PETR4 follows BOVA11 with beta 1, plus `shock` on day `shock_at`."""
    rng = random.Random(3)
    stock, market = 40.0, 150.0
    for i, day in enumerate(days):
        if i:
            m = rng.gauss(0, 0.01)
            market *= 1 + m
            stock *= 1 + m + rng.gauss(0, 0.006) + (shock if i == shock_at else 0)
        db.add(DailyPrice(ticker="PETR4", trade_date=day, close=Decimal(f"{stock:.2f}")))
        db.add(DailyPrice(ticker=BENCHMARK, trade_date=day, close=Decimal(f"{market:.2f}")))


def test_impact_of_a_material_fact(db: Session):
    petro = add_company(db)
    days = sessions(200)
    add_prices(db, days, shock_at=180, shock=-0.08)
    # Delivered on day 180; a release the same day is the same event.
    add_filing(db, petro, "1", "Fato Relevante", days[180])
    add_filing(db, petro, "2", "Press-release", days[180])
    add_filing(db, petro, "3", "Apresentações a analistas/agentes do mercado", days[180])
    add_filing(db, petro, "4", "Fato Relevante", days[30])  # too early: no history
    db.add(
        Payout(
            ticker="PETR4",
            record_date=days[0],
            kind="DIVIDENDO",
            amount=Decimal("0.5"),
            fetched_on=days[-1],
        )
    )
    db.commit()

    body = client.get("/impact/petr4").json()

    assert body["ticker"] == "PETR4"
    assert body["benchmark"] == "BOVA11"
    assert body["prices_through"] == str(days[-1])
    assert body["payouts_adjusted"] is True
    assert body["method"]["event_window"] == [-1, 1]
    recent, early = body["events"]  # newest first; the presentation is not an event
    assert [d["doc_type"] for d in recent["documents"]] == ["Fato Relevante", "Press-release"]
    study = recent["study"]
    assert study["day_zero"] == str(days[180])
    assert study["significant"] is True and study["z"] < -2
    assert study["car"] == pytest.approx(-0.08, abs=0.03)
    assert study["flags"] == []
    assert early["study"] is None


def test_impact_flags_missing_payouts(db: Session):
    petro = add_company(db)
    days = sessions(200)
    add_prices(db, days, shock_at=150, shock=0.0)
    add_filing(db, petro, "1", "Fato Relevante", days[150])
    add_filing(db, petro, "2", "Fato Relevante", days[151])  # the next session
    db.commit()

    body = client.get("/impact/PETR4").json()

    assert body["payouts_adjusted"] is False
    for event in body["events"]:
        assert "payouts_not_adjusted" in event["study"]["flags"]
        assert "overlapping_event" in event["study"]["flags"]


def test_impact_of_an_unknown_ticker_is_404(db: Session):
    assert client.get("/impact/MGLU3").status_code == 404


# ------------------------------------------------------------------ sync


def cotahist_zip(lines: list[str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("COTAHIST.TXT", "\n".join(lines).encode("latin-1"))
    return buffer.getvalue()


def fake_b3(responses: dict[str, bytes], requested: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        body = responses.get(str(request.url))
        return httpx.Response(200, content=body) if body else httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sync_closes_backfills_years_then_reads_daily_files(db: Session):
    petro = add_company(db)
    add_filing(db, petro, "1", "Fato Relevante", date(2026, 3, 10))
    db.commit()
    lines_2025 = [
        cotahist_line("PETR4", "20251230", 1000),
        cotahist_line(BENCHMARK, "20251230", 1000, bdi="14", spec="CI"),
        cotahist_line("MGLU3", "20251230", 900),  # any round-lot share: kept for the network
        cotahist_line("IBOV11", "20251230", 750000, spec="IBO/"),  # round lot, not a share
        cotahist_line("XPML11", "20251230", 10000, bdi="12", spec="CI"),  # a real estate fund
    ]
    responses = {
        # The network needs the year before the window: 2024 too.
        annual_url(2024): cotahist_zip([cotahist_line(BENCHMARK, "20241230", 900, bdi="14")]),
        annual_url(2025): cotahist_zip(lines_2025),
        daily_url(date(2026, 1, 2)): cotahist_zip([cotahist_line("PETR4", "20260102", 1100)]),
        # Dec 31st, Jan 1st (no session) and the other days: 404, nothing to load.
    }
    requested: list[str] = []

    loaded = prices.sync_closes(db, fake_b3(responses, requested), date(2026, 1, 6))

    assert loaded == {"years": 2, "days": 1, "rows": 5}
    stored = set(db.scalars(select(DailyPrice.ticker).distinct()))
    assert stored == {"PETR4", BENCHMARK, "MGLU3"}
    # Sessions after the last close in the database, weekdays only.
    days = [date(2025, 12, 31)] + [date(2026, 1, d) for d in (1, 2, 5, 6)]
    assert [u for u in requested if "_D" in u] == [daily_url(d) for d in days]

    # Run again: both years are complete, so only the days after the last benchmark close.
    requested.clear()
    prices.sync_closes(db, fake_b3(responses, requested), date(2026, 1, 6))
    assert not [u for u in requested if "_A" in u]


def test_a_year_loaded_without_volumes_is_read_again(db: Session):
    """Rows stored before every round-lot share was kept have no volume."""
    db.add(DailyPrice(ticker=BENCHMARK, trade_date=date(2026, 1, 5), close=Decimal(100)))
    db.commit()
    responses = {
        annual_url(y): cotahist_zip(
            [cotahist_line(t, f"{y}0105", 1000) for t in (BENCHMARK, "MGLU3")]
        )
        for y in (2024, 2025, 2026)
    }
    requested: list[str] = []

    prices.sync_closes(db, fake_b3(responses, requested), date(2026, 1, 5))

    assert annual_url(2026) in requested
    volume = db.scalar(select(DailyPrice.volume).where(DailyPrice.ticker == BENCHMARK))
    assert volume == Decimal("100000.00")


def test_sync_payouts_replaces_history_and_counts_against_the_limit(db: Session, monkeypatch):
    monkeypatch.setattr(prices, "get_settings", lambda: _Settings(enabled=True, limit=140))

    class Provider:
        name = "dados-b3"
        calls: list[str] = []

        def fetch(self, kind: str, ticker: str) -> dict:
            self.calls.append(ticker)
            return {
                "proventos": [
                    {"tipo_acao": "PN", "tipo": "JCP", "valor": 0.2, "data_com": "2026-08-21"},
                    {"tipo_acao": "ON", "tipo": "JCP", "valor": 0.3, "data_com": "2026-08-21"},
                ],
                "citacao": "Fonte: dados-b3",
            }

    provider = Provider()
    monkeypatch.setattr(prices, "get_provider", lambda: provider)
    db.add(
        Payout(
            ticker="PETR4",
            record_date=date(2020, 1, 1),
            kind="OLD",
            amount=Decimal(1),
            fetched_on=date(2026, 1, 1),
        )
    )
    db.commit()
    day = date(2026, 12, 7)

    done = prices.sync_payouts(db, day)

    assert done["tickers"] == len(prices.SCOPED_TICKERS)
    petr4 = db.scalars(select(Payout).where(Payout.ticker == "PETR4")).all()
    assert [(p.kind, p.amount) for p in petr4] == [("JCP", Decimal("0.2"))]
    petr3 = db.scalars(select(Payout).where(Payout.ticker == "PETR3")).all()
    assert [(p.kind, p.amount) for p in petr3] == [("JCP", Decimal("0.3"))]
    assert db.scalar(select(func.count()).select_from(MarketCache)) == len(prices.SCOPED_TICKERS)

    # Same day again: nothing fetched.
    provider.calls.clear()
    prices.sync_payouts(db, day)
    assert provider.calls == []


def test_sync_payouts_is_skipped_when_market_data_is_off(db: Session, monkeypatch):
    monkeypatch.setattr(prices, "get_settings", lambda: _Settings(enabled=False, limit=140))
    assert prices.sync_payouts(db, date(2026, 12, 7)) == {"skipped": 1}


class _Settings:
    def __init__(self, enabled: bool, limit: int) -> None:
        self.market_data_enabled = enabled
        self.market_daily_limit = limit


def test_delivery_date_is_the_event_date_not_the_reference_date(db: Session):
    """An earnings release refers to the quarter's end but becomes public weeks later."""
    petro = add_company(db)
    days = sessions(200)
    add_prices(db, days, shock_at=180, shock=0.0)
    db.add(
        Document(
            company_id=petro.id,
            source="ipe",
            source_id="9",
            doc_type="Press-release",
            reference_date=days[100],  # quarter end
            delivered_on=days[180],
            source_url="https://www.rad.cvm.gov.br/9",
        )
    )
    db.commit()
    (event,) = client.get("/impact/PETR4").json()["events"]
    assert event["delivered_on"] == str(days[180])
    assert event["study"]["day_zero"] == str(days[180])
    assert timedelta(0) < days[180] - days[100]
