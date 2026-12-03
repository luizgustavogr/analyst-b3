"""Parsing stage: a stored PDF -> chunks with page ranges (status `parsed`).

Which documents are parsed: those in `searchable_documents` (current version,
not a duplicate) whose type is in PARSED_DOC_TYPES. Queued by download_document
when a file arrives, and by a sweep in every collection job, which picks up
anything a lost message left behind.

Failure handling:
- storage or tokenizer download unavailable -> transient, retried with backoff;
- a PDF that can't be read -> deterministic, so the document is marked failed
  (and the error goes to Sentry) instead of retrying the same error;
- a PDF that hangs -> time limit, then marked failed;
- a PDF that crashes the worker process (PyMuPDF is C code) -> the message is
  NOT put back in the queue (reject_on_worker_lost=False), otherwise that one
  file would crash the worker forever (a "poison message"). The document stays
  `downloaded` and the next sweep tries again, at most once per collection.
"""

import sentry_sdk
from celery import Task
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.cvm.scope import PARSED_DOC_TYPES
from app.db.models import Chunk, Document, DocumentStatus
from app.db.session import SessionLocal
from app.parsing.chunker import chunk_pages
from app.parsing.pdf import extract_pages
from app.parsing.tokens import count_tokens
from app.storage.s3 import get_storage
from app.workers.celery_app import celery_app
from app.workers.embed import enqueue_embed
from app.workers.failures import mark_failed

log = get_logger(__name__)
settings = get_settings()

MAX_RETRIES = 5
TASK_NAME = "parse.document"


def _backoff(task: Task) -> int:
    return min(30 * 2**task.request.retries, 900)


def is_parseable(db: Session, doc: Document) -> bool:
    if doc.doc_type not in PARSED_DOC_TYPES:
        return False
    # A document that failed in parsing may retry (e.g. a message replayed from the DLQ).
    ready = doc.status == DocumentStatus.DOWNLOADED or (
        doc.status == DocumentStatus.FAILED and doc.failed_stage == "parse"
    )
    if not ready:
        return False
    searchable = db.scalar(
        text("SELECT 1 FROM searchable_documents WHERE id = :id"), {"id": doc.id}
    )
    return searchable is not None


def pending_parse_ids(db: Session) -> list[int]:
    return list(
        db.scalars(
            text(
                "SELECT id FROM searchable_documents "
                "WHERE status = 'downloaded' AND doc_type = ANY(:types)"
            ),
            {"types": sorted(PARSED_DOC_TYPES)},
        )
    )


def enqueue_parse(document_id: int) -> None:
    celery_app.send_task(TASK_NAME, args=[document_id])


def _fail(document_id: int, error: str) -> None:
    mark_failed(document_id, "parse", error)


@celery_app.task(
    name=TASK_NAME,
    bind=True,
    max_retries=MAX_RETRIES,
    soft_time_limit=settings.parse_time_limit_seconds,
    time_limit=settings.parse_time_limit_seconds + 30,
    reject_on_worker_lost=False,
)
def parse_document(self: Task, document_id: int) -> None:
    log_ = log.bind(document_id=document_id)

    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is None or not is_parseable(db, doc):
            return
        storage_key = doc.storage_key

    try:
        pdf = get_storage().get(storage_key)
        count_tokens("")  # loads (and on first use downloads) the tokenizer
    except Exception as exc:
        raise self.retry(exc=exc, countdown=_backoff(self)) from exc

    try:
        pages = extract_pages(pdf)
        chunks = chunk_pages(
            pages,
            max_tokens=settings.chunk_max_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
            count=count_tokens,
        )
    except SoftTimeLimitExceeded:
        _fail(document_id, f"parse timed out after {settings.parse_time_limit_seconds}s")
        log_.warning("parse_timed_out")
        return
    except Exception as exc:
        sentry_sdk.capture_exception(exc)
        _fail(document_id, f"parse failed: {exc!r}")
        log_.exception("parse_failed")
        return

    if not chunks:
        _fail(document_id, "no extractable text (scanned PDF?)")
        log_.warning("parse_no_text", pages=len(pages))
        return

    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is None or not is_parseable(db, doc):  # changed while we were parsing
            return
        # Replace, never append: re-parsing must not duplicate chunks.
        db.execute(delete(Chunk).where(Chunk.document_id == document_id))
        db.add_all(
            Chunk(
                document_id=document_id,
                chunk_index=i,
                content=c.content,
                page_start=c.page_start,
                page_end=c.page_end,
                token_count=c.token_count,
            )
            for i, c in enumerate(chunks)
        )
        doc.status = DocumentStatus.PARSED
        doc.failed_stage = None
        doc.page_count = len(pages)
        doc.error = None
        db.commit()
    log_.info("document_parsed", pages=len(pages), chunks=len(chunks))
    enqueue_embed(document_id)
