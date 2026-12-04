"""Admin token on the routes that change state; reading stays open."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def test_actions_require_the_admin_token():
    r = client.post("/ingest", json={"years": [2026]})

    assert r.status_code == 401


def test_wrong_token_is_refused():
    r = client.post("/ingest", json={"years": [2026]}, headers={"X-Admin-Token": "wrong"})

    assert r.status_code == 401


def test_actions_are_off_when_no_token_is_configured(monkeypatch):
    """Secure by default: no ADMIN_TOKEN means the routes refuse, not open."""
    monkeypatch.setattr(get_settings(), "admin_token", None)

    r = client.post("/ingest", headers={"X-Admin-Token": "anything"})

    assert r.status_code == 403


@pytest.mark.parametrize("path", ["/health", "/usage"])
def test_reading_needs_no_token(path, monkeypatch):
    from app.db.session import get_db

    class Db:
        def execute(self, *_a, **_k):
            class R:
                def one(self):
                    return type("U", (), {"today": 0, "minute": 0})()

            return R()

    app.dependency_overrides[get_db] = lambda: Db()
    try:
        assert client.get(path).status_code == 200
    finally:
        app.dependency_overrides.clear()
