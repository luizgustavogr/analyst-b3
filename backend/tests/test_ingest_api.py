"""/ingest and /jobs routes, with the database and the queue replaced by fakes."""

import uuid
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app.db.models import IngestionJob, JobStatus
from app.db.session import get_db
from app.main import app
from app.workers import dispatch
from tests.conftest import ADMIN_HEADERS

client = TestClient(app, headers=ADMIN_HEADERS)


class FakeSession:
    """Just enough of a SQLAlchemy session for the routes."""

    def __init__(self) -> None:
        self.jobs: dict[uuid.UUID, IngestionJob] = {}

    def add(self, job: IngestionJob) -> None:
        # Server defaults don't run without a database; fill them like Postgres would.
        job.id = uuid.uuid4()
        job.status = JobStatus.QUEUED
        job.attempts = 0
        job.created_at = datetime.now(UTC)
        self.jobs[job.id] = job

    def commit(self) -> None:
        pass

    def get(self, _model, job_id):
        return self.jobs.get(job_id)


@pytest.fixture
def db():
    session = FakeSession()
    app.dependency_overrides[get_db] = lambda: session
    yield session
    app.dependency_overrides.clear()


@pytest.fixture
def published(monkeypatch):
    sent = []
    monkeypatch.setattr(
        dispatch.celery_app, "send_task", lambda name, args: sent.append((name, args))
    )
    return sent


def test_ingest_registers_the_job_and_publishes_it(db, published):
    response = client.post("/ingest", json={"years": [2026, 2025, 2026]})

    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert published == [("collect.run_collection", [job_id])]
    assert db.jobs[uuid.UUID(job_id)].payload == {"years": [2025, 2026]}


def test_ingest_without_body_collects_the_default_years(db, published):
    response = client.post("/ingest")

    assert response.status_code == 202
    (job,) = db.jobs.values()
    assert job.payload["years"][-1] == date.today().year


def test_ingest_rejects_years_cvm_does_not_have(db, published):
    response = client.post("/ingest", json={"years": [1999]})

    assert response.status_code == 422
    assert published == []


def test_ingest_marks_the_job_failed_when_the_queue_is_down(db, monkeypatch):
    def broker_down(*_args, **_kwargs):
        raise ConnectionError("rabbitmq unavailable")

    monkeypatch.setattr(dispatch.celery_app, "send_task", broker_down)

    response = client.post("/ingest", json={"years": [2026]})

    assert response.status_code == 503
    (job,) = db.jobs.values()
    assert job.status == JobStatus.FAILED


def test_get_job_reports_progress(db, published):
    job_id = client.post("/ingest", json={"years": [2026]}).json()["job_id"]

    response = client.get(f"/jobs/{job_id}")

    assert response.status_code == 200
    assert response.json()["status"] == "queued"


def test_get_unknown_job_is_404(db):
    assert client.get(f"/jobs/{uuid.uuid4()}").status_code == 404
