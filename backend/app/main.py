from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import (
    ask,
    companies,
    documents,
    events,
    forum,
    health,
    impact,
    ingest,
    network,
    sources,
)
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.sentry import init_sentry

settings = get_settings()
configure_logging(settings.log_level, json_logs=not settings.is_local)
sentry_enabled = init_sentry(settings, component="api")
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    log.info("api_started", env=settings.app_env, sentry=sentry_enabled)
    yield
    log.info("api_stopped")


app = FastAPI(
    title="Analista B3",
    description="Perguntas sobre empresas da B3 respondidas com documentos da CVM.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(documents.router)
app.include_router(ask.router)
app.include_router(companies.router)
app.include_router(forum.router)
app.include_router(impact.router)
app.include_router(network.router)
app.include_router(events.router)
app.include_router(sources.router)
