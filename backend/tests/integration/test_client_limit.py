"""Per-client daily limit on the routes that call the LLM (app/api/limits.py)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import limits
from app.core.config import get_settings
from app.db.models import ClientRequest
from app.main import app

client = TestClient(app)


@pytest.fixture
def limit_of_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "client_daily_limit", 2)


def test_each_client_gets_its_own_share(db: Session, limit_of_two: None) -> None:
    limits.register(db, "203.0.113.7", "/ask")
    limits.register(db, "203.0.113.7", "/agent")
    with pytest.raises(limits.ClientLimitExceeded) as exc:
        limits.register(db, "203.0.113.7", "/ask")
    assert exc.value.retry_after_seconds > 0

    limits.register(db, "198.51.100.1", "/ask")  # someone else is not affected
    assert db.scalar(select(func.count()).select_from(ClientRequest)) == 3


def test_yesterday_does_not_count_and_old_rows_are_deleted(db: Session, limit_of_two: None) -> None:
    now = datetime.now(UTC)
    for days in (1, 3):
        db.add(
            ClientRequest(client="203.0.113.7", route="/ask", created_at=now - timedelta(days=days))
        )
    db.commit()

    limits.register(db, "203.0.113.7", "/ask")
    limits.register(db, "203.0.113.7", "/ask")

    kept = db.scalars(select(ClientRequest.created_at)).all()
    assert len(kept) == 3  # the 3-day-old row is gone: IPs are kept 2 days at most


@pytest.mark.parametrize("route", ["/ask", "/agent", "/agent/stream"])
def test_routes_refuse_over_the_limit(db: Session, limit_of_two: None, route: str) -> None:
    for _ in range(2):
        limits.register(db, "testclient", route)  # TestClient's client address

    r = client.post(route, json={"question": "lucro da Petrobras?"})

    assert r.status_code == 429
    assert "perguntas por dia" in r.json()["detail"]
    assert int(r.headers["Retry-After"]) > 0


def test_forged_forwarded_for_does_not_reset_the_limit(db: Session, limit_of_two: None) -> None:
    """The client IP is never read from X-Forwarded-For by our code: only uvicorn
    reads it, and only from our nginx (FORWARDED_ALLOW_IPS). A client that sends a
    new fake IP on every request is still the same client."""
    for _ in range(2):
        limits.register(db, "testclient", "/ask")

    r = client.post(
        "/ask",
        json={"question": "lucro da Petrobras?"},
        headers={"X-Forwarded-For": "198.51.100.99", "X-Real-IP": "198.51.100.99"},
    )

    assert r.status_code == 429
