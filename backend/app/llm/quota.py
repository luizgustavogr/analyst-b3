"""Quota guard: never send Gemini a call the free tier would refuse.

Google's free tier allows this project 500 calls/day (reset at midnight
Pacific time) and 15/minute for gemini-3.5-flash-lite. Each call is logged in
llm_calls BEFORE it is sent; a new call is refused locally when the last
minute or the current quota day is full. Limits sit a little below Google's
(450/day, 14/minute), so a burst never reaches them.

Checking and reserving happen under a Postgres advisory lock: two requests
arriving together can't both see "449 of 450" and both go through. It works
across API replicas, since the state lives in Postgres, not in memory.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import LlmCall

_LOCK_KEY = 815_2026  # arbitrary, unique to this lock


class QuotaExceeded(RuntimeError):
    def __init__(self, scope: str, retry_after_seconds: int) -> None:
        super().__init__(f"LLM {scope} limit reached; retry in {retry_after_seconds}s")
        self.scope = scope
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class Usage:
    calls_today: int
    daily_limit: int
    calls_last_minute: int
    minute_limit: int
    resets_at: datetime  # next quota day, in UTC


def day_start(now: datetime, tz: str) -> datetime:
    """Start of the quota day `now` falls in (Google resets at midnight Pacific time)."""
    """Start of the quota day that `now` falls in (Google resets at midnight Pacific)."""
    local = now.astimezone(ZoneInfo(tz))
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def limits_for(model: str) -> tuple[int, int]:
    """(daily, per-minute) limits. Google sets the free-tier quota per model: a
    separate judge model (e.g. gemini-3.8-flash, 20/day) has a pool of its own, apart
    from the answering model's 500/day."""
    s = get_settings()
    # The answering model comes first: when it also judges, both share its pool
    # (Google counts per model), and /ask must keep its full limit.
    if model != s.gemini_model and model == s.eval_judge_model:
        return s.eval_judge_daily_limit, s.eval_judge_minute_limit
    return s.llm_daily_limit, s.llm_minute_limit


def usage(db: Session, now: datetime | None = None, model: str | None = None) -> Usage:
    """Calls of one model (default: the answering model) in the current quota windows."""
    s = get_settings()
    model = model or s.gemini_model
    now = now or datetime.now(UTC)
    start = day_start(now, s.llm_quota_timezone)
    row = db.execute(
        text(
            "SELECT count(*) FILTER (WHERE created_at >= :day) AS today, "
            "       count(*) FILTER (WHERE created_at >  :minute) AS minute "
            "  FROM llm_calls WHERE model = :model AND created_at >= least(:day, :minute)"
        ),
        {"day": start, "minute": now - timedelta(minutes=1), "model": model},
    ).one()
    daily, minute = limits_for(model)
    return Usage(
        calls_today=row.today,
        daily_limit=daily,
        calls_last_minute=row.minute,
        minute_limit=minute,
        resets_at=(start + timedelta(days=1)).astimezone(UTC),
    )


def reserve(db: Session, model: str, purpose: str) -> int:
    """Logs a call about to be made and returns its id, or raises QuotaExceeded."""
    now = datetime.now(UTC)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})
    current = usage(db, now, model)
    if current.calls_today >= current.daily_limit:
        db.rollback()
        raise QuotaExceeded("daily", int((current.resets_at - now).total_seconds()) + 1)
    if current.calls_last_minute >= current.minute_limit:
        db.rollback()
        raise QuotaExceeded("per-minute", 60)
    call = LlmCall(model=model, purpose=purpose)
    db.add(call)
    db.commit()  # releases the lock
    return call.id


def finish(
    db: Session,
    call_id: int,
    status: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> None:
    call = db.get(LlmCall, call_id)
    if call is not None:
        call.status = status
        call.input_tokens = input_tokens
        call.output_tokens = output_tokens
        db.commit()
