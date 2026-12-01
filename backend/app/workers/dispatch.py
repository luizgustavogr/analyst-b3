"""Starting work: shared by the API, the scheduler (Celery Beat) and the workers.

Tasks are published by name, so callers (the API) don't import the task code.
"""

from datetime import date

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Document, DocumentStatus, IngestionJob, JobStatus
from app.workers.celery_app import celery_app

COLLECT_JOB = "collect"


def default_years() -> list[int]:
    return list(range(get_settings().collect_first_year, date.today().year + 1))


def start_collection(db: Session, years: list[int]) -> IngestionJob:
    """Registers the job, then publishes it.

    The row is committed BEFORE publishing, so the worker always finds it. If
    publishing fails, the job is marked failed rather than left queued forever.
    """
    job = IngestionJob(job_type=COLLECT_JOB, payload={"years": sorted(set(years))})
    db.add(job)
    db.commit()
    try:
        # By name: the API doesn't import the task code.
        celery_app.send_task("collect.run_collection", args=[str(job.id)])
    except Exception as exc:
        job.status = JobStatus.FAILED
        job.error = f"could not publish the job: {exc}"
        db.commit()
        raise
    return job


class NotRetryable(Exception):
    """The document can't be retried (wrong status, or its failed stage has no retry yet)."""


def retry_stage(doc: Document) -> str | None:
    """Which stage a failed document failed in, judged by how far it got.

    Without a stored file it failed downloading. Later stages (parse, embed)
    will add their own rule here when they exist.
    """
    if doc.status != DocumentStatus.FAILED:
        return None
    if doc.storage_key is None:
        return "download"
    return None


def retry_document(db: Session, doc: Document) -> None:
    """Puts a failed document back in the pipeline, at the stage where it failed."""
    stage = retry_stage(doc)
    if stage is None:
        raise NotRetryable(
            f"document {doc.id} is {doc.status.value}; only failed downloads can be retried"
        )
    doc.status = DocumentStatus.PENDING
    doc.error = None
    db.commit()
    celery_app.send_task("collect.download_document", args=[doc.id])
