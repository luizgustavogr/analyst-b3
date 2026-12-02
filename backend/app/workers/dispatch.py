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
    """Only failed documents can be retried."""


# Failed stage -> (status the document goes back to, task that redoes the stage)
_STAGES = {
    "download": (DocumentStatus.PENDING, "collect.download_document"),
    "parse": (DocumentStatus.DOWNLOADED, "parse.document"),
    "embed": (DocumentStatus.PARSED, "embed.document"),
}


def retry_stage(doc: Document) -> str | None:
    """The stage a failed document failed in (recorded by the stage itself)."""
    if doc.status != DocumentStatus.FAILED:
        return None
    return doc.failed_stage


def retry_document(db: Session, doc: Document) -> None:
    """Puts a failed document back in the pipeline, at the stage where it failed."""
    stage = retry_stage(doc)
    if stage not in _STAGES:
        raise NotRetryable(f"document {doc.id} is {doc.status.value}; only failed ones retry")
    status, task = _STAGES[stage]
    doc.status = status
    doc.failed_stage = None
    doc.error = None
    db.commit()
    celery_app.send_task(task, args=[doc.id])
