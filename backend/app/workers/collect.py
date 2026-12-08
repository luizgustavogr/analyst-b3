"""Collection stage: CVM -> Postgres (metadata and numbers) + S3 (PDFs).

Tasks:
- run_collection: one /ingest job. Syncs the companies, registers the IPE
  filings of each year and loads the DFP/ITR statements. Each new PDF becomes
  its own download_document task.
- download_document: downloads one PDF, stores it in S3, marks it `downloaded`.
- scheduled_collection: daily trigger (Celery Beat) for the current year.

Every step is idempotent (upserts keyed by CVM ids, file hash), so a retried
or re-delivered message never duplicates data.
"""

import hashlib
import io
import tempfile
import zipfile
from datetime import UTC, date, datetime
from itertools import batched
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from celery import Task
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.cvm import client as cvm
from app.cvm.ipe import latest_flags, parse_ipe
from app.cvm.registry import parse_registry
from app.cvm.scope import COMPANIES, PARSED_DOC_TYPES, REPORT_TYPES, STATEMENTS
from app.cvm.statements import member_name, parse_statement
from app.db.models import (
    Company,
    Document,
    DocumentStatus,
    FinancialStatement,
    IngestionJob,
    JobStatus,
)
from app.db.session import SessionLocal
from app.storage.s3 import get_storage
from app.workers.celery_app import celery_app
from app.workers.dispatch import start_collection
from app.workers.embed import enqueue_embed, pending_embed_ids
from app.workers.failures import mark_failed
from app.workers.parse import enqueue_parse, pending_parse_ids

log = get_logger(__name__)
settings = get_settings()

MAX_RETRIES = 5
INSERT_BATCH = 2000  # rows per INSERT; stays well under Postgres' 65k parameter limit


# ---------------------------------------------------------------- retries


def _will_retry(task: Task, exc: BaseException) -> bool:
    return cvm.is_transient(exc) and task.request.retries < task.max_retries


def _retry_or_raise(task: Task, exc: BaseException) -> None:
    """Transient failures retry with exponential backoff (30s, 60s, 120s... up to 15 min).

    Anything else, or retries exhausted, propagates: the task fails, Sentry gets
    the error and the message is moved to the dead letter queue.
    """
    if _will_retry(task, exc):
        raise task.retry(exc=exc, countdown=min(30 * 2**task.request.retries, 900))
    raise exc


def _read_csv(data: bytes | io.BufferedIOBase) -> io.TextIOWrapper:
    """CVM's files are Latin-1 encoded."""
    raw = io.BytesIO(data) if isinstance(data, bytes) else data
    return io.TextIOWrapper(raw, encoding="latin-1", newline="")


# ---------------------------------------------------------------- steps


def sync_companies(db: Session, client: cvm.CvmClient) -> dict[str, int]:
    """Upserts the in-scope companies from CVM's registry. Returns cvm_code -> company id."""
    registry = parse_registry(
        _read_csv(client.get_bytes(cvm.registry_url(settings))), set(COMPANIES)
    )
    missing = set(COMPANIES) - set(registry)
    if missing:
        log.warning("companies_missing_from_registry", cvm_codes=sorted(missing))

    for company in registry.values():
        values = {
            "cvm_code": company.cvm_code,
            "cnpj": company.cnpj,
            "name": company.name,
            "sector": company.sector,
            "tickers": COMPANIES[company.cvm_code].tickers,
            "statement_layout": COMPANIES[company.cvm_code].layout,
        }
        db.execute(
            insert(Company)
            .values(values)
            .on_conflict_do_update(
                index_elements=[Company.cvm_code],
                set_={k: v for k, v in values.items() if k != "cvm_code"},
            )
        )
    db.commit()
    rows = db.execute(select(Company.cvm_code, Company.id).where(Company.cvm_code.in_(COMPANIES)))
    return {code: company_id for code, company_id in rows}


def register_filings(
    db: Session, client: cvm.CvmClient, year: int, companies: dict[str, int]
) -> int:
    """Registers the year's IPE filings as `pending` documents. Returns how many are in scope."""
    try:
        archive = client.get_bytes(cvm.ipe_url(settings, year))
    except Exception as exc:
        if cvm.is_not_found(exc):
            log.info("ipe_year_not_published", year=year)
            return 0
        raise

    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        with zf.open(zf.namelist()[0]) as member:
            filings = parse_ipe(_read_csv(member), set(companies))

    latest = latest_flags(filings)
    for filing in filings:
        values = {
            "company_id": companies[filing.cvm_code],
            "source": "ipe",
            "source_id": filing.source_id,
            "doc_type": filing.doc_type,
            "title": filing.title,
            "reference_date": filing.reference_date,
            "delivered_on": filing.delivered_on,
            "version": filing.version,
            "is_latest": latest[filing.source_id],
            "source_url": filing.url,
        }
        # Metadata is refreshed on every run; status and file columns belong to the
        # pipeline and are never touched here.
        db.execute(
            insert(Document)
            .values(values)
            .on_conflict_do_update(
                index_elements=[Document.source, Document.source_id],
                set_={
                    k: values[k]
                    for k in ("doc_type", "title", "delivered_on", "version", "is_latest")
                },
            )
        )
    db.commit()
    log.info("ipe_filings_registered", year=year, filings=len(filings))
    return len(filings)


def load_statements(
    db: Session, client: cvm.CvmClient, report_type: str, year: int, companies: dict[str, int]
) -> int:
    """Loads one DFP/ITR yearly file into financial_statements. Returns rows inserted."""
    inserted = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "statements.zip"
        try:
            client.download_to_file(cvm.statements_url(settings, report_type, year), path)
        except Exception as exc:
            if cvm.is_not_found(exc):  # e.g. the DFP of the current year only exists next year
                log.info("statements_not_published", report_type=report_type, year=year)
                return 0
            raise

        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            for statement in STATEMENTS:
                for consolidated in (True, False):
                    name = member_name(report_type, statement, consolidated, year)
                    if name not in names:
                        continue
                    with zf.open(name) as member:
                        rows = parse_statement(
                            _read_csv(member),
                            report_type=report_type,
                            statement=statement,
                            consolidated=consolidated,
                            cvm_codes=set(companies),
                        )
                        for batch in batched(rows, INSERT_BATCH):
                            inserted += _insert_statement_rows(db, batch, companies)
                    db.commit()

    _refresh_latest_statements(db, report_type)
    db.commit()
    log.info("statements_loaded", report_type=report_type, year=year, inserted=inserted)
    return inserted


def _insert_statement_rows(
    db: Session, batch: tuple[dict[str, Any], ...], companies: dict[str, int]
) -> int:
    values = [
        {k: v for k, v in row.items() if k != "cvm_code"}
        | {"company_id": companies[row["cvm_code"]]}
        for row in batch
    ]
    # RETURNING lists only the rows actually inserted (conflicts are skipped);
    # rowcount is unreliable for multi-row inserts.
    result = db.execute(
        insert(FinancialStatement)
        .values(values)
        .on_conflict_do_nothing(constraint="uq_financial_statements_row")
        .returning(FinancialStatement.id)
    )
    return len(result.all())


def _refresh_latest_statements(db: Session, report_type: str) -> None:
    """Only the highest version of each filing (company + reference date) stays is_latest."""
    db.execute(
        text(
            """
            UPDATE financial_statements fs
               SET is_latest = (fs.version = m.max_version)
              FROM (SELECT company_id, reference_date, max(version) AS max_version
                      FROM financial_statements
                     WHERE report_type = :report_type
                     GROUP BY company_id, reference_date) m
             WHERE fs.report_type = :report_type
               AND fs.company_id = m.company_id
               AND fs.reference_date = m.reference_date
               AND fs.is_latest IS DISTINCT FROM (fs.version = m.max_version)
            """
        ),
        {"report_type": report_type},
    )


def enqueue_pending_downloads(db: Session) -> int:
    """Queues every pending document, including ones left over by earlier runs.

    Queuing a document twice is harmless: download_document skips anything
    that is no longer pending.
    """
    ids = db.scalars(select(Document.id).where(Document.status == DocumentStatus.PENDING)).all()
    for document_id in ids:
        download_document.delay(document_id)
    return len(ids)


# ---------------------------------------------------------------- job bookkeeping


def _update_job(job_id: UUID, **fields: Any) -> None:
    with SessionLocal() as db:
        job = db.get(IngestionJob, job_id)
        if job is not None:
            for key, value in fields.items():
                setattr(job, key, value)
            db.commit()


# ---------------------------------------------------------------- tasks


@celery_app.task(name="collect.run_collection", bind=True, max_retries=MAX_RETRIES)
def run_collection(self: Task, job_id: str) -> None:
    job_uuid = UUID(job_id)
    structlog.contextvars.bind_contextvars(job_id=job_id)
    try:
        with SessionLocal() as db:
            job = db.get(IngestionJob, job_uuid)
            if job is None or job.status == JobStatus.SUCCEEDED:
                log.info("job_skipped", reason="missing" if job is None else "already done")
                return
            years: list[int] = job.payload["years"]
            job.status = JobStatus.RUNNING
            job.attempts += 1
            job.started_at = job.started_at or datetime.now(UTC)
            db.commit()

        try:
            result = _collect(years)
        except Exception as exc:
            final = not _will_retry(self, exc)
            _update_job(
                job_uuid,
                status=JobStatus.FAILED if final else JobStatus.QUEUED,
                error=repr(exc),
                finished_at=datetime.now(UTC) if final else None,
            )
            _retry_or_raise(self, exc)

        _update_job(
            job_uuid,
            status=JobStatus.SUCCEEDED,
            error=None,
            finished_at=datetime.now(UTC),
            payload={"years": years, "result": result},
        )
        log.info("collection_finished", **result)
    finally:
        structlog.contextvars.unbind_contextvars("job_id")


def _collect(years: list[int]) -> dict[str, Any]:
    with SessionLocal() as db, cvm.CvmClient(settings) as client:
        companies = sync_companies(db, client)
        filings = statement_rows = 0
        for year in years:
            filings += register_filings(db, client, year, companies)
            for report_type in REPORT_TYPES:
                statement_rows += load_statements(db, client, report_type, year, companies)
        queued = enqueue_pending_downloads(db)
        # Sweep: stored files never parsed (e.g. a lost message, a worker crash).
        parses = pending_parse_ids(db)
        for document_id in parses:
            enqueue_parse(document_id)
        embeds = pending_embed_ids(db)
        for document_id in embeds:
            enqueue_embed(document_id)
    return {
        "companies": len(companies),
        "filings_in_scope": filings,
        "statement_rows_inserted": statement_rows,
        "downloads_queued": queued,
        "parses_queued": len(parses),
        "embeds_queued": len(embeds),
    }


@celery_app.task(
    name="collect.download_document",
    bind=True,
    max_retries=MAX_RETRIES,
    rate_limit=settings.cvm_download_rate_limit,
)
def download_document(self: Task, document_id: int) -> None:
    log_ = log.bind(document_id=document_id)

    # No database session is held while waiting on the network.
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        # A document that failed downloading is accepted too, so a message replayed from
        # the dead letter queue actually retries. Anything else is done or belongs to
        # a later stage.
        failed_here = doc is not None and (
            doc.status == DocumentStatus.FAILED and doc.failed_stage == "download"
        )
        if doc is None or not (doc.status == DocumentStatus.PENDING or failed_here):
            return
        url, cvm_code = doc.source_url, doc.company.cvm_code

    try:
        content = _fetch(url)
    except Exception as exc:
        if not _will_retry(self, exc):
            mark_failed(document_id, "download", f"download failed: {exc!r}")
        _retry_or_raise(self, exc)

    if not content.startswith(b"%PDF"):
        # Not worth retrying: CVM answered, just not with a PDF.
        mark_failed(document_id, "download", f"not a PDF (starts with {content[:16]!r})")
        log_.warning("document_not_pdf")
        return

    content_hash = hashlib.sha256(content).hexdigest()
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        original = db.scalar(
            select(Document).where(
                Document.content_hash == content_hash, Document.id != document_id
            )
        )
        if original is not None:
            # e.g. a re-filing with the very same file: point to the original, whose
            # content is used instead (see the searchable_documents view).
            doc.status = DocumentStatus.DUPLICATE
            doc.duplicate_of_id = original.id
            doc.storage_key = original.storage_key
            doc.error = None
            doc.failed_stage = None
            db.commit()
            log_.info("document_duplicate", original_id=original.id)
            return

        key = f"ipe/{cvm_code}/{doc.source_id}.pdf"
        try:
            get_storage().put(key, content, "application/pdf")
        except Exception as exc:
            # Storage being down is temporary by nature.
            raise self.retry(exc=exc, countdown=min(30 * 2**self.request.retries, 900)) from exc

        doc.content_hash = content_hash
        doc.storage_key = key
        doc.status = DocumentStatus.DOWNLOADED
        doc.failed_stage = None
        doc.error = None
        try:
            db.commit()
        except IntegrityError as exc:
            # Another worker stored the same file in the meantime; the retry will
            # find it and mark this one as a duplicate.
            db.rollback()
            raise self.retry(exc=exc, countdown=5) from exc
        parse_next = doc.doc_type in PARSED_DOC_TYPES
    log_.info("document_downloaded", storage_key=key, size=len(content))
    if parse_next:
        # The parse task makes the final call (current version, not a duplicate...).
        enqueue_parse(document_id)


def _fetch(url: str) -> bytes:
    with cvm.CvmClient(settings) as client:
        return client.get_bytes(url)


@celery_app.task(name="collect.scheduled_collection")
def scheduled_collection() -> None:
    with SessionLocal() as db:
        job = start_collection(db, [date.today().year])
    log.info("scheduled_collection_started", job_id=str(job.id))
