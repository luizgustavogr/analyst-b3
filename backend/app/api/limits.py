"""Per-client daily limits: questions (/ask, /agent) and forum posts, each its own.

The quota guard (app/llm/quota.py) protects the project from Google: it never
sends a call the free tier would refuse. But it doesn't tell visitors apart, so a
single script could spend the whole day's quota and leave everyone else with 429
until it resets. This limit gives each client a share of the day.

Two layers, each for one kind of abuse:
- nginx (frontend/nginx.conf) refuses bursts per IP before they reach Python;
- this module caps each client per quota day, which a slow, patient client
  would otherwise get around.

Who the client is: request.client, which uvicorn fills from X-Forwarded-For ONLY
when the request comes from our nginx (FORWARDED_ALLOW_IPS in docker-compose.yml).
Reading that header here would let anyone send a different "IP" on every request
and never hit the limit.
"""

import ipaddress
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ClientRequest
from app.db.session import get_db
from app.llm.quota import day_start

_LOCK_KEY = 815_2027  # arbitrary; the second lock argument is the client
RETENTION = timedelta(days=2)


class ClientLimitExceeded(RuntimeError):
    def __init__(self, limit: int, retry_after_seconds: int) -> None:
        super().__init__(f"client daily limit ({limit}) reached; retry in {retry_after_seconds}s")
        self.limit = limit
        self.retry_after_seconds = retry_after_seconds


def client_key(host: str | None) -> str:
    """The address the limit counts. IPv6 is reduced to its /64: a home or a phone
    usually gets a whole /64, so counting single addresses would give one person
    billions of fresh "clients"."""
    if not host:
        return "unknown"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host[:50]  # not an IP (e.g. "testclient" in tests)
    if ip.version == 6:
        if ip.ipv4_mapped:  # ::ffff:1.2.3.4 is the IPv4 client 1.2.3.4
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def _limit(bucket: str) -> int:
    s = get_settings()
    return {"llm": s.client_daily_limit, "forum": s.forum_daily_limit}[bucket]


def register(
    db: Session, client: str, route: str, now: datetime | None = None, *, bucket: str = "llm"
) -> None:
    """Counts one request for `client` in `bucket`, or raises ClientLimitExceeded.

    Each bucket is its own allowance: "llm" for questions, "forum" for posts.
    """
    s = get_settings()
    limit = _limit(bucket)
    now = now or datetime.now(UTC)
    start = day_start(now, s.llm_quota_timezone)
    # Lock per client: two requests from the same client can't both see "14 of 15"
    # and both go through; different clients don't wait for each other.
    db.execute(
        text("SELECT pg_advisory_xact_lock(:key, hashtext(:client))"),
        {"key": _LOCK_KEY, "client": client},
    )
    asked = db.scalar(
        select(func.count())
        .select_from(ClientRequest)
        .where(
            ClientRequest.client == client,
            ClientRequest.bucket == bucket,
            ClientRequest.created_at >= start,
        )
    )
    if asked >= limit:
        db.rollback()
        retry_after = int((start + timedelta(days=1) - now).total_seconds()) + 1
        raise ClientLimitExceeded(limit, retry_after)
    db.execute(delete(ClientRequest).where(ClientRequest.created_at < now - RETENTION))
    db.add(ClientRequest(client=client, route=route[:30], bucket=bucket))
    db.commit()  # releases the lock


def request_client(request: Request) -> str:
    return client_key(request.client.host if request.client else None)


def _enforce(request: Request, db: Session, bucket: str, what: str) -> None:
    try:
        register(db, request_client(request), request.url.path, bucket=bucket)
    except ClientLimitExceeded as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"limite de {exc.limit} {what} por dia atingido para este endereço",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc


def limit_client(request: Request, db: Annotated[Session, Depends(get_db)]) -> None:
    """FastAPI dependency for the routes that call the LLM."""
    _enforce(request, db, "llm", "perguntas")


def limit_forum_post(request: Request, db: Session) -> None:
    """Called by the forum's write routes (not a dependency: the operator is exempt)."""
    _enforce(request, db, "forum", "publicações no fórum")
