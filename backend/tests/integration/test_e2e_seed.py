"""The e2e seed fills what the browser tests open, and refuses a database with data."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.events import service as events_service
from app.main import app
from app.network import service as network_service
from tests import e2e_seed

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_caches():
    network_service._cache.clear()
    events_service._cache.clear()
    yield
    network_service._cache.clear()
    events_service._cache.clear()


def test_seed_fills_the_pages_the_browser_opens(db: Session):
    e2e_seed.seed()

    network = client.get("/network").json()
    assert len(network["nodes"]) >= 8
    events = client.get("/events").json()["events"]
    assert {"copom", "oil", "ore"} <= {e["kind"] for e in events}
    impact = client.get("/impact/PETR4").json()
    assert any(e["study"] for e in impact["events"])

    with pytest.raises(SystemExit):
        e2e_seed.seed()  # never over existing data
