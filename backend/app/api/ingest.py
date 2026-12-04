"""Ingestion: start a collection job and follow its progress.

POST /ingest only registers the job and publishes it to the queue, then answers
202 right away; the work happens in the workers. GET /jobs/{id} reports how it went.
"""

from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.security import IsAdmin, require_admin
from app.db.models import IngestionJob, JobStatus
from app.db.session import get_db
from app.workers.dispatch import default_years, start_collection

router = APIRouter(tags=["ingestion"])

DbSession = Annotated[Session, Depends(get_db)]

# CVM's open data portal has IPE files from 2003 and DFP/ITR files from 2010/2011.
FIRST_AVAILABLE_YEAR = 2011


class IngestRequest(BaseModel):
    years: list[int] | None = Field(
        default=None,
        description="Years to collect. Default: from COLLECT_FIRST_YEAR to the current year.",
        examples=[[2025, 2026]],
    )

    @field_validator("years")
    @classmethod
    def years_in_range(cls, years: list[int] | None) -> list[int] | None:
        if years is None:
            return None
        if not years:
            raise ValueError("give at least one year, or omit the field")
        current = date.today().year
        out_of_range = [y for y in years if not FIRST_AVAILABLE_YEAR <= y <= current]
        if out_of_range:
            raise ValueError(f"years must be between {FIRST_AVAILABLE_YEAR} and {current}")
        return years


class JobOut(BaseModel):
    id: UUID
    job_type: str
    status: JobStatus
    payload: dict[str, Any]
    attempts: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    model_config = {"from_attributes": True}

    @classmethod
    def of(cls, job: IngestionJob, show_error: bool) -> "JobOut":
        """`error` holds the raw exception, which can name internal hosts and
        services: only the operator sees it. The status stays public."""
        out = cls.model_validate(job)
        return out if show_error else out.model_copy(update={"error": None})


@router.post("/ingest", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(require_admin)])
def ingest(db: DbSession, request: IngestRequest | None = None) -> dict[str, str]:
    years = (request.years if request else None) or default_years()
    try:
        job = start_collection(db, years)
    except Exception as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "the job queue is unavailable"
        ) from exc
    return {"job_id": str(job.id), "status": job.status.value}


@router.get("/jobs")
def list_jobs(
    db: DbSession, admin: IsAdmin, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[JobOut]:
    """The most recent jobs first (the operations panel)."""
    jobs = db.scalars(
        select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(limit)
    ).all()
    return [JobOut.of(j, show_error=admin) for j in jobs]


@router.get("/jobs/{job_id}")
def get_job(job_id: UUID, db: DbSession, admin: IsAdmin) -> JobOut:
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
    return JobOut.of(job, show_error=admin)
