from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app

client = TestClient(app)


def test_liveness_does_not_depend_on_external_services():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_returns_503_when_database_is_down():
    class DatabaseDown:
        def execute(self, *_args, **_kwargs):
            raise ConnectionError("postgres unavailable")

    app.dependency_overrides[get_db] = lambda: DatabaseDown()
    try:
        response = client.get("/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["postgres"] == "down"
