"""GET /sources: the newest data of each automatic collection, and whether it is late."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import sources as api
from app.db.models import CopomMeeting, DailyPrice, GdeltDay, IngestionJob, JobStatus
from app.main import app

client = TestClient(app)
TODAY = date(2026, 12, 9)  # a Wednesday


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(api, "today", lambda: TODAY)


def price(ticker: str, day: date) -> DailyPrice:
    return DailyPrice(ticker=ticker, trade_date=day, close=Decimal(10), volume=None)


@pytest.mark.parametrize(
    ("latest", "status", "age"),
    [(None, "empty", None), (date(2026, 12, 4), "ok", 5), (date(2026, 12, 3), "late", 6)],
)
def test_a_source_is_late_past_its_tolerance(latest, status, age):
    assert api.status_of(latest, TODAY, 5) == (status, age)


def test_sources_report_their_newest_data(db: Session):
    db.add_all(
        [
            price("BOVA11", date(2026, 12, 8)),
            price("USDBRL", date(2026, 12, 8)),
            price("BRENT", date(2026, 12, 1)),  # FRED is a week behind: still fine
            price("IRONORE", date(2026, 11, 20)),  # the feed stopped
            CopomMeeting(number=282, day=date(2026, 11, 4), title="Copom mantém a Selic"),
            GdeltDay(day=date(2026, 12, 8), articles=100, top_urls=[], files=96),
            GdeltDay(day=date(2026, 12, 9), articles=10, top_urls=[], files=20),  # partial
            IngestionJob(
                job_type="collect",
                status=JobStatus.SUCCEEDED,
                finished_at=datetime(2026, 12, 9, 10, 5, tzinfo=UTC),  # 07:05 in São Paulo
            ),
            IngestionJob(
                job_type="collect",
                status=JobStatus.FAILED,
                finished_at=datetime(2026, 12, 10, 10, 5, tzinfo=UTC),
            ),
        ]
    )
    db.commit()

    body = client.get("/sources").json()

    assert body["checked_on"] == "2026-12-09"
    by_id = {s["id"]: s for s in body["sources"]}
    assert list(by_id) == ["cvm", "closes", "payouts", "ptax", "brent", "ore", "copom", "gdelt"]
    assert by_id["cvm"]["latest"] == "2026-12-09" and by_id["cvm"]["status"] == "ok"
    assert by_id["closes"]["age_days"] == 1 and by_id["closes"]["status"] == "ok"
    assert by_id["brent"]["status"] == "ok"
    assert by_id["ore"]["status"] == "late" and by_id["ore"]["age_days"] == 19
    assert by_id["copom"]["status"] == "ok"
    assert by_id["gdelt"]["latest"] == "2026-12-08"  # the partial day doesn't count
    assert by_id["payouts"]["status"] == "empty" and by_id["payouts"]["latest"] is None
