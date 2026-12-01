"""Postgres connection.

We use synchronous SQLAlchemy: Celery (the workers) is synchronous, so the API
and the workers can share the same database code. FastAPI runs sync routes
in a thread pool, so the API doesn't block.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

# pool_pre_ping: checks the connection before using it; avoids errors after a DB restart.
engine = create_engine(get_settings().database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: opens one session per request and always closes it."""
    with SessionLocal() as session:
        yield session
