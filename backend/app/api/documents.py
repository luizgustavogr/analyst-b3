"""Documents: see where each one is in the pipeline and retry the ones that failed.

Retrying here is the business view (a document in the database). The raw
messages left in the dead letter queues are handled by the operations
command `python -m app.workers.dlq`.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import any_, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import Company, Document, DocumentStatus
from app.db.session import get_db
from app.workers.dispatch import NotRetryable, retry_document, retry_stage

router = APIRouter(prefix="/documents", tags=["documents"])

DbSession = Annotated[Session, Depends(get_db)]


class DocumentOut(BaseModel):
    id: int
    company: str  # first ticker, e.g. "PETR3"
    doc_type: str
    title: str | None
    reference_date: date
    version: int
    is_latest: bool
    status: DocumentStatus
    error: str | None
    duplicate_of_id: int | None

    @classmethod
    def of(cls, doc: Document) -> "DocumentOut":
        return cls(
            id=doc.id,
            company=doc.company.tickers[0] if doc.company.tickers else doc.company.cvm_code,
            doc_type=doc.doc_type,
            title=doc.title,
            reference_date=doc.reference_date,
            version=doc.version,
            is_latest=doc.is_latest,
            status=doc.status,
            error=doc.error,
            duplicate_of_id=doc.duplicate_of_id,
        )


@router.get("")
def list_documents(
    db: DbSession,
    status_: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    ticker: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentOut]:
    query = (
        select(Document)
        .options(joinedload(Document.company))
        .order_by(Document.reference_date.desc(), Document.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if status_ is not None:
        query = query.where(Document.status == status_)
    if ticker is not None:
        query = query.join(Company).where(ticker.upper() == any_(Company.tickers))
    return [DocumentOut.of(doc) for doc in db.scalars(query)]


@router.post("/retry-failed", status_code=status.HTTP_202_ACCEPTED)
def retry_failed(db: DbSession) -> dict[str, int]:
    """Retries every failed document whose failed stage supports retrying."""
    failed = db.scalars(select(Document).where(Document.status == DocumentStatus.FAILED)).all()
    retried = 0
    for doc in failed:
        if retry_stage(doc) is not None:
            retry_document(db, doc)
            retried += 1
    return {"retried": retried, "not_retryable": len(failed) - retried}


@router.post("/{document_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry(document_id: int, db: DbSession) -> DocumentOut:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "document not found")
    try:
        retry_document(db, doc)
    except NotRetryable as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return DocumentOut.of(doc)
