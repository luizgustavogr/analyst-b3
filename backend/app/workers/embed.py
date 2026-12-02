"""Embedding stage: a parsed document's chunks -> vectors (status `embedded`).

Queued by parse_document when a document is parsed, and by the sweep in every
collection job. All chunks of a document are embedded in one task and saved in
one transaction, so a document is either fully searchable or not at all.

Each chunk records how its vector was made (chunks.embedding_model: model,
ONNX file, context header version), so changing any of them shows which
vectors are stale.
"""

import sentry_sdk
from celery import Task
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Chunk, Company, Document, DocumentStatus
from app.db.session import SessionLocal
from app.embedding.context import ChunkContext, embedding_signature, passage_text
from app.embedding.encoder import get_encoder
from app.workers.celery_app import celery_app
from app.workers.failures import mark_failed

log = get_logger(__name__)
settings = get_settings()

MAX_RETRIES = 5
TASK_NAME = "embed.document"


def current_signature() -> str:
    return embedding_signature(
        settings.embedding_model, settings.embedding_onnx_file, settings.embedding_context_header
    )


def is_embeddable(db: Session, doc: Document) -> bool:
    ready = doc.status == DocumentStatus.PARSED or (
        doc.status == DocumentStatus.FAILED and doc.failed_stage == "embed"
    )
    if not ready:
        return False
    searchable = db.scalar(
        text("SELECT 1 FROM searchable_documents WHERE id = :id"), {"id": doc.id}
    )
    return searchable is not None


def pending_embed_ids(db: Session) -> list[int]:
    return list(db.scalars(text("SELECT id FROM searchable_documents WHERE status = 'parsed'")))


def enqueue_embed(document_id: int) -> None:
    celery_app.send_task(TASK_NAME, args=[document_id])


@celery_app.task(
    name=TASK_NAME,
    bind=True,
    max_retries=MAX_RETRIES,
    soft_time_limit=settings.embed_time_limit_seconds,
    time_limit=settings.embed_time_limit_seconds + 30,
    # A crash (e.g. out of memory) must not requeue the message forever; the
    # document stays parsed and the next sweep tries again.
    reject_on_worker_lost=False,
)
def embed_document(self: Task, document_id: int) -> None:
    log_ = log.bind(document_id=document_id)

    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is None or not is_embeddable(db, doc):
            return
        company = db.get(Company, doc.company_id)
        ctx = ChunkContext(
            company=company.name,
            ticker=company.tickers[0] if company.tickers else None,
            doc_type=doc.doc_type,
            title=doc.title,
            reference_date=doc.reference_date,
        )
        chunks = db.execute(
            select(Chunk.id, Chunk.content)
            .where(Chunk.document_id == document_id)
            .order_by(Chunk.chunk_index)
        ).all()

    if not chunks:
        mark_failed(document_id, "embed", "no chunks to embed")
        return

    try:
        encoder = get_encoder()  # downloads the model on first use (cached volume)
    except Exception as exc:
        raise self.retry(exc=exc, countdown=min(30 * 2**self.request.retries, 900)) from exc

    texts = [passage_text(c.content, ctx, settings.embedding_context_header) for c in chunks]
    try:
        vectors = encoder.embed_passages(texts)
    except SoftTimeLimitExceeded:
        mark_failed(
            document_id, "embed", f"embedding timed out after {settings.embed_time_limit_seconds}s"
        )
        log_.warning("embed_timed_out", chunks=len(chunks))
        return
    except Exception as exc:
        sentry_sdk.capture_exception(exc)
        mark_failed(document_id, "embed", f"embedding failed: {exc!r}")
        log_.exception("embed_failed")
        return

    signature = current_signature()
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is None or not is_embeddable(db, doc):  # changed meanwhile (e.g. re-parsed)
            return
        current_ids = set(db.scalars(select(Chunk.id).where(Chunk.document_id == document_id)))
        if current_ids != {c.id for c in chunks}:  # re-parsed meanwhile: these vectors are stale
            log_.info("embed_skipped_chunks_changed")
            return
        db.execute(
            update(Chunk),
            [
                {"id": c.id, "embedding": vector.tolist(), "embedding_model": signature}
                for c, vector in zip(chunks, vectors, strict=True)
            ],
        )
        doc.status = DocumentStatus.EMBEDDED
        doc.failed_stage = None
        doc.error = None
        db.commit()
    log_.info("document_embedded", chunks=len(chunks))
