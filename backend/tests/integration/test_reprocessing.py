"""Reprocessing failures: the documents API (real Postgres) and the DLQ tool (real RabbitMQ)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from kombu import Connection, Exchange, Queue
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Company, Document, DocumentStatus, IngestionJob, JobStatus
from app.main import app
from app.workers import collect, dlq
from tests.conftest import ADMIN_HEADERS
from tests.integration.conftest import FakeCvm, FakeStorage

client = TestClient(app, headers=ADMIN_HEADERS)


def make_documents(db: Session) -> dict[str, Document]:
    company = Company(cvm_code="9512", cnpj="33000167000101", name="PETROBRAS", tickers=["PETR3"])
    db.add(company)
    db.flush()

    def doc(
        source_id: str,
        status: DocumentStatus,
        storage_key: str | None = None,
        failed_stage: str | None = None,
    ) -> Document:
        return Document(
            company_id=company.id,
            source="ipe",
            source_id=source_id,
            doc_type="Press-release",
            reference_date="2026-03-31",
            source_url=f"https://rad.example/{source_id}",
            status=status,
            storage_key=storage_key,
            failed_stage=failed_stage,
            error="boom" if status == DocumentStatus.FAILED else None,
        )

    key = "ipe/9512/{}.pdf"
    docs = {
        "failed_download": doc("1", DocumentStatus.FAILED, failed_stage="download"),
        "failed_parse": doc("2", DocumentStatus.FAILED, key.format(2), failed_stage="parse"),
        "failed_embed": doc("4", DocumentStatus.FAILED, key.format(4), failed_stage="embed"),
        "downloaded": doc("3", DocumentStatus.DOWNLOADED, key.format(3)),
    }
    db.add_all(docs.values())
    db.commit()
    return docs


# ---------------------------------------------------------------- documents API


def test_list_documents_filters_by_status_and_ticker(db: Session):
    make_documents(db)

    failed = client.get("/documents", params={"status": "failed"}).json()
    other_company = client.get("/documents", params={"ticker": "vale3"}).json()

    assert sorted(d["status"] for d in failed) == ["failed", "failed", "failed"]
    assert failed[0]["company"] == "PETR3"
    assert other_company == []


PUBLIC = TestClient(app)  # a visitor: no token
WRONG_TOKEN = TestClient(app, headers={"X-Admin-Token": "not-the-token"})


def test_error_detail_is_for_the_operator_only(db: Session):
    """The raw error can name internal hosts, tables and row contents."""
    make_documents(db)
    failed = {"status": "failed"}

    as_admin = client.get("/documents", params=failed).json()
    as_public = PUBLIC.get("/documents", params=failed).json()
    as_guess = WRONG_TOKEN.get("/documents", params=failed)

    assert {d["error"] for d in as_admin} == {"boom"}
    assert {d["error"] for d in as_public} == {None}
    # A wrong token is not refused (it would tell a guesser nothing new): public view.
    assert as_guess.status_code == 200
    assert {d["error"] for d in as_guess.json()} == {None}
    # What is public stays public: the status and which stage failed.
    assert {d["status"] for d in as_public} == {"failed"}


def test_job_error_detail_is_for_the_operator_only(db: Session):
    job = IngestionJob(
        job_type="collect",
        status=JobStatus.FAILED,
        payload={"years": [2026]},
        error="OperationalError('connection to server at \"172.30.250.4\" failed')",
    )
    db.add(job)
    db.commit()

    assert client.get(f"/jobs/{job.id}").json()["error"].startswith("OperationalError")
    assert PUBLIC.get(f"/jobs/{job.id}").json()["error"] is None
    assert WRONG_TOKEN.get("/jobs").json()[0]["error"] is None
    assert PUBLIC.get("/jobs").json()[0]["status"] == "failed"


def test_retry_puts_a_failed_download_back_in_the_queue(db: Session, published):
    doc = make_documents(db)["failed_download"]

    response = client.post(f"/documents/{doc.id}/retry")

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["error"] is None
    assert published == [("collect.download_document", [doc.id])]


def test_retry_refuses_documents_that_did_not_fail(db: Session, published):
    doc = make_documents(db)["downloaded"]

    response = client.post(f"/documents/{doc.id}/retry")

    assert response.status_code == 409
    assert published == []


def test_retry_unknown_document_is_404(db: Session):
    assert client.post("/documents/999/retry").status_code == 404


def test_retry_failed_sends_each_document_back_to_the_stage_it_failed_in(db: Session, published):
    docs = make_documents(db)

    response = client.post("/documents/retry-failed")

    assert response.json() == {"retried": 3, "not_retryable": 0}
    assert sorted(published) == sorted(
        [
            ("collect.download_document", [docs["failed_download"].id]),
            ("parse.document", [docs["failed_parse"].id]),
            ("embed.document", [docs["failed_embed"].id]),
        ]
    )
    db.expire_all()
    back = {name: db.get(Document, d.id) for name, d in docs.items()}
    assert back["failed_download"].status == DocumentStatus.PENDING
    assert back["failed_parse"].status == DocumentStatus.DOWNLOADED
    assert back["failed_embed"].status == DocumentStatus.PARSED
    assert all(d.failed_stage is None for d in back.values())


def test_download_task_ignores_documents_that_failed_in_a_later_stage(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    """A stale download message must not re-download a document that failed parsing."""
    doc = make_documents(db)["failed_parse"]

    collect.download_document(doc.id)

    assert cvm.requested == []


def test_download_task_retries_a_failed_document(db: Session, cvm: FakeCvm, storage: FakeStorage):
    """What makes replaying a dead download message actually do something."""
    doc = make_documents(db)["failed_download"]
    cvm.responses[doc.source_url] = b"%PDF-1.6 back online"

    collect.download_document(doc.id)

    db.expire_all()
    doc = db.scalars(select(Document).where(Document.id == doc.id)).one()
    assert doc.status == DocumentStatus.DOWNLOADED
    assert doc.error is None


# ---------------------------------------------------------------- dead letter queues


@pytest.fixture
def stage():
    """A throwaway queue pair (<stage> + <stage>.dead), never the real ones."""
    name = f"test-{uuid.uuid4().hex[:8]}"
    with Connection(get_settings().rabbitmq_url) as conn:
        channel = conn.channel()
        Queue(name, Exchange(name, type="direct"), routing_key=name).bind(channel).declare()
        Queue(f"{name}.dead").bind(channel).declare()
        yield name
        for queue in (name, f"{name}.dead"):
            channel.queue_delete(queue)
        channel.exchange_delete(name)


def put_dead_message(stage: str, document_id: int) -> None:
    """A message shaped like one Celery dead-lettered after using all its retries."""
    with Connection(get_settings().rabbitmq_url) as conn:
        conn.Producer().publish(
            [[document_id], {}, {}],
            routing_key=f"{stage}.dead",
            serializer="json",
            headers={
                "task": "collect.download_document",
                "id": f"task-{document_id}",
                "retries": 5,
                "x-death": [{"count": 1, "reason": "rejected", "queue": stage}],
            },
        )


def take_all(queue: str) -> list:
    with Connection(get_settings().rabbitmq_url) as conn:
        bound = Queue(queue, no_declare=True).bind(conn.channel())
        messages = []
        while (message := bound.get(no_ack=True, accept=["json"])) is not None:
            messages.append(message)
        return messages


def test_listing_shows_dead_messages_without_removing_them(stage: str):
    put_dead_message(stage, 7)

    listed = dlq.list_dead(stage)
    listed_again = dlq.list_dead(stage)

    assert [(m.task, m.args, m.retries, m.deaths) for m in listed] == [
        ("collect.download_document", [7], 5, 1)
    ]
    assert len(listed_again) == 1


def test_replay_moves_messages_back_with_a_fresh_set_of_retries(stage: str):
    put_dead_message(stage, 7)
    put_dead_message(stage, 8)

    assert dlq.replay(stage, limit=1) == 1
    assert dlq.replay(stage) == 1

    back = take_all(stage)
    assert [m.decode()[0] for m in back] == [[7], [8]]
    assert all(m.headers["retries"] == 0 for m in back)
    assert all("x-death" not in m.headers for m in back)
    assert dlq.list_dead(stage) == []


def test_purge_requires_confirmation(stage: str):
    put_dead_message(stage, 7)

    assert dlq.main(["purge", "collect"]) == 1  # no --yes: refused before touching anything
    assert dlq.purge(stage) == 1
    assert dlq.list_dead(stage) == []


# ---------------------------------------------------------------- operations panel


def test_summary_counts_documents_by_type_and_status(db: Session):
    make_documents(db)

    rows = client.get("/documents/summary").json()

    assert {"doc_type": "Press-release", "status": "failed", "count": 3} in rows
    assert {"doc_type": "Press-release", "status": "downloaded", "count": 1} in rows


def test_summary_separates_old_versions_and_unparsed_types(db: Session):
    """'downloaded' must mean 'waiting to be parsed', not 'left alone on purpose'."""
    docs = make_documents(db)
    current = docs["downloaded"]
    db.add_all(
        [
            # An older version of the same filing, replaced by a resubmission.
            Document(
                company_id=current.company_id,
                source="ipe",
                source_id="0",
                doc_type="Press-release",
                reference_date="2026-03-31",
                source_url="https://rad.example/0",
                status=DocumentStatus.DOWNLOADED,
                storage_key="ipe/9512/0.pdf",
                version=1,
                is_latest=False,
            ),
            # A type we collect but don't parse.
            Document(
                company_id=current.company_id,
                source="ipe",
                source_id="9",
                doc_type="Apresentações a analistas/agentes do mercado",
                reference_date="2026-03-31",
                source_url="https://rad.example/9",
                status=DocumentStatus.DOWNLOADED,
                storage_key="ipe/9512/9.pdf",
            ),
        ]
    )
    db.commit()

    rows = client.get("/documents/summary").json()

    assert {"doc_type": "Press-release", "status": "superseded", "count": 1} in rows
    assert {"doc_type": "Press-release", "status": "downloaded", "count": 1} in rows
    assert {"doc_type": "Press-release", "status": "failed", "count": 3} in rows
    assert {
        "doc_type": "Apresentações a analistas/agentes do mercado",
        "status": "archived",
        "count": 1,
    } in rows


def test_pdf_is_served_inline_so_links_can_open_at_a_page(db: Session, monkeypatch):
    from app.api import documents as documents_api

    class Storage:
        def get(self, key):
            assert key == "ipe/9512/3.pdf"
            return b"%PDF-1.6 fake"

    monkeypatch.setattr(documents_api, "get_storage", lambda: Storage())
    doc = make_documents(db)["downloaded"]

    r = client.get(f"/documents/{doc.id}/pdf")

    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    assert r.content == b"%PDF-1.6 fake"


def test_pdf_of_a_document_not_downloaded_is_404(db: Session):
    doc = make_documents(db)["failed_download"]

    assert client.get(f"/documents/{doc.id}/pdf").status_code == 404


def test_jobs_are_listed_newest_first(db: Session, published):
    first = client.post("/ingest", json={"years": [2025]}).json()["job_id"]
    second = client.post("/ingest", json={"years": [2026]}).json()["job_id"]

    jobs = client.get("/jobs").json()

    assert [j["id"] for j in jobs][:2] == [second, first]
