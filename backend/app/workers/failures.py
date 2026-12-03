"""Marking a document as failed, in one place for every pipeline stage."""

from typing import Literal

from app.db.models import Document, DocumentStatus
from app.db.session import SessionLocal

Stage = Literal["download", "parse", "embed"]


def mark_failed(document_id: int, stage: Stage, error: str) -> None:
    """Records the failure and the stage it happened in, so a retry resumes there."""
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if doc is not None:
            doc.status = DocumentStatus.FAILED
            doc.failed_stage = stage
            doc.error = error
            db.commit()
