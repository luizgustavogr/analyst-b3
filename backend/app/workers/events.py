"""Sources of the macro events (app/events): Copom meetings and GDELT news volume.

Task sync_events (daily, Celery Beat, after sync_prices; also run by hand):
- Copom: the last meetings from Banco Central, upserted (a new one appears the
  evening it ends).
- GDELT: the days still missing in gdelt_days, newest first, at most
  GDELT_DAYS_PER_RUN a run (about 30 s each). The year of history is loaded once
  by hand with sync_gdelt(..., max_days=None), and can be stopped and resumed.

Oil and dollar shocks need no task: they are read from daily_prices.
Each source fails on its own: one being down leaves the other's events in place.
"""

from datetime import date, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import CopomMeeting, GdeltDay
from app.db.session import SessionLocal
from app.market import copom, gdelt, macro
from app.market.service import today
from app.workers.celery_app import celery_app

log = get_logger(__name__)

GDELT_HISTORY = timedelta(days=365)  # a year: the window of the market network
GDELT_DAYS_PER_RUN = 3  # the daily task stays short; the backfill is run by hand
GDELT_RECENT = timedelta(days=3)  # a partial day this recent may still get its slots


def sync_copom(db: Session, http: httpx.Client) -> int:
    response = http.get(copom.COPOM_URL, params=copom.copom_params())
    response.raise_for_status()
    meetings = list(copom.parse_meetings(response.json()))
    if meetings:
        stmt = insert(CopomMeeting).values(
            [{"number": m.number, "day": m.day, "title": m.title} for m in meetings]
        )
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["number"],
                set_={"day": stmt.excluded.day, "title": stmt.excluded.title},
            )
        )
    db.commit()
    return len(meetings)


def gdelt_days_to_read(db: Session, day: date) -> list[date]:
    """Days of the last year not read, or read partially while still recent; newest first."""
    first = day - GDELT_HISTORY
    read = dict(db.execute(select(GdeltDay.day, GdeltDay.files).where(GdeltDay.day >= first)).all())
    yesterday = day - timedelta(days=1)  # today's files are not all out yet
    days = [yesterday - timedelta(days=i) for i in range((yesterday - first).days + 1)]
    return [
        d
        for d in days
        if d not in read or (read[d] < gdelt.SLOTS_PER_DAY and d >= day - GDELT_RECENT)
    ]


def sync_gdelt(
    db: Session, http: httpx.Client, day: date, max_days: int | None = GDELT_DAYS_PER_RUN
) -> int:
    """Reads the missing days (all of them with max_days=None), committing each one."""
    pending = gdelt_days_to_read(db, day)
    done = 0
    for d in pending[:max_days] if max_days is not None else pending:
        row = gdelt.fetch_day(http, d).summary()
        stmt = insert(GdeltDay).values(row)
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["day"],
                set_={k: stmt.excluded[k] for k in ("articles", "tone", "top_urls", "files")},
            )
        )
        db.commit()
        done += 1
        log.info("gdelt_day_read", day=str(d), articles=row["articles"], files=row["files"])
    return done


@celery_app.task(name="collect.sync_events")
def sync_events() -> dict[str, Any]:
    day = today()
    timeout = get_settings().cvm_http_timeout_seconds
    result: dict[str, Any] = {}
    with SessionLocal() as db:
        try:
            with macro.macro_client(timeout) as http:
                result["copom"] = sync_copom(db, http)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("copom_sync_failed", error=repr(exc))
            db.rollback()
            result["copom"] = "failed"
        try:
            with gdelt.gdelt_client(timeout) as http:
                result["gdelt_days"] = sync_gdelt(db, http, day)
        except (httpx.HTTPError, ValueError, OSError) as exc:
            log.warning("gdelt_sync_failed", error=repr(exc))
            db.rollback()
            result["gdelt_days"] = "failed"
    log.info("events_synced", **result)
    return result
