"""Health checks.

/health       -> liveness: is the process up? (touches nothing external)
/health/ready -> readiness: can it serve traffic? (checks the database)

Splitting them is standard for orchestrators (Docker, Kubernetes): if the
database goes down, the API should not be restarted (liveness ok), only taken
out of the load balancer until the database is back (readiness fails).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.session import get_db

router = APIRouter(tags=["health"])
log = get_logger(__name__)

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/health")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(response: Response, db: DbSession) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        log.warning("readiness_failed", dependency="postgres", error=str(exc))
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "postgres": "down"}
    return {"status": "ok", "postgres": "up"}
