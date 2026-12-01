"""Starting jobs: shared by the API (/ingest) and the scheduler (Celery Beat)."""

from datetime import date

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import IngestionJob, JobStatus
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
