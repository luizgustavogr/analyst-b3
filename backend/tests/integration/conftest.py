"""Fixtures for tests that use a real Postgres.

- The test database is created if missing and migrated with the same Alembic
  migrations as production, so the tests also prove the migrations work.
- Every test starts with empty tables.
- Only what is outside our system is faked: CVM (FakeCvm) and S3 (FakeStorage).
"""

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from app.db.session import SessionLocal, engine
from app.workers import collect
from app.workers.celery_app import celery_app

BACKEND_DIR = Path(__file__).resolve().parents[2]
TABLES = (
    "companies, documents, chunks, financial_statements, ingestion_jobs, llm_calls, market_cache,"
    " client_requests, forum_topics, forum_replies, forum_reports, daily_prices, payouts,"
    " copom_meetings, gdelt_days"
)


@pytest.fixture(scope="session", autouse=True)
def test_database() -> None:
    url = make_url(get_settings().database_url)
    assert url.database.endswith("_test"), "refusing to run integration tests on a non-test DB"

    # CREATE DATABASE can't run inside a transaction, hence AUTOCOMMIT on the
    # server's default "postgres" database.
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")


@pytest.fixture
def db() -> Iterator[Session]:
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    with SessionLocal() as session:
        yield session


# ---------------------------------------------------------------- fake CVM


def latin1_zip(files: dict[str, str]) -> bytes:
    """A ZIP like CVM's: Latin-1 CSV files inside."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content.encode("latin-1"))
    return buffer.getvalue()


class FakeCvm:
    """Stands in for CvmClient: serves `responses[url]`, 404 for anything else."""

    def __init__(self) -> None:
        self.responses: dict[str, bytes] = {}
        self.requested: list[str] = []

    # CvmClient(settings) is replaced by this instance; calling it returns itself.
    def __call__(self, _settings) -> "FakeCvm":
        return self

    def __enter__(self) -> "FakeCvm":
        return self

    def __exit__(self, *_exc) -> None:
        pass

    def get_bytes(self, url: str) -> bytes:
        self.requested.append(url)
        if url not in self.responses:
            request = httpx.Request("GET", url)
            raise httpx.HTTPStatusError(
                "not found", request=request, response=httpx.Response(404, request=request)
            )
        return self.responses[url]

    def download_to_file(self, url: str, dest: Path) -> None:
        dest.write_bytes(self.get_bytes(url))


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    def get(self, key: str) -> bytes:
        return self.objects[key]


@pytest.fixture
def cvm(monkeypatch) -> FakeCvm:
    fake = FakeCvm()
    monkeypatch.setattr(collect.cvm, "CvmClient", fake)
    return fake


@pytest.fixture
def storage(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(collect, "get_storage", lambda: fake)
    return fake


@pytest.fixture
def queued(monkeypatch) -> list[int]:
    """Download tasks that would have been published to RabbitMQ."""
    sent: list[int] = []
    monkeypatch.setattr(collect.download_document, "delay", sent.append)
    return sent


@pytest.fixture(autouse=True)
def published(monkeypatch) -> list[tuple[str, list]]:
    """Every task published by name, recorded instead of sent: integration tests use
    the real RabbitMQ, and a real message would be picked up by the running workers."""
    sent: list[tuple[str, list]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, args: sent.append((name, args)))
    return sent
