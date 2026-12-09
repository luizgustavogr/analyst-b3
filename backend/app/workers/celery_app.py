"""Celery application: queues, reliability settings and the schedule.

One queue per kind of work, so each is scaled and reprocessed on its own:
- collect: short orchestration jobs (one per /ingest call or daily run);
- download: one task per PDF, rate limited. Kept apart so a backlog of
  hundreds of downloads never delays a new job;
- parse: one task per stored PDF (CPU-bound), PDF -> chunks;
- embed: one task per parsed document, chunks -> vectors.

Every queue has a dead letter queue (<name>.dead): a task that fails for good
is moved there by RabbitMQ instead of disappearing, so it can be inspected
and replayed.
"""

from celery import Celery
from celery.schedules import crontab
from celery.signals import beat_init, celeryd_init, worker_ready
from kombu import Exchange, Queue

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.sentry import init_sentry

settings = get_settings()
log = get_logger(__name__)

STAGES = ("collect", "download", "parse", "embed")

DEAD_LETTER_EXCHANGE = Exchange("dead_letter", type="direct")


def _stage_queue(name: str) -> Queue:
    return Queue(
        name,
        Exchange(name, type="direct"),
        routing_key=name,
        queue_arguments={
            "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE.name,
            "x-dead-letter-routing-key": f"{name}.dead",
        },
    )


def _dead_letter_queue(name: str) -> Queue:
    return Queue(f"{name}.dead", DEAD_LETTER_EXCHANGE, routing_key=f"{name}.dead")


celery_app = Celery(
    "analista_b3",
    broker=settings.rabbitmq_url,
    include=[
        "app.workers.collect",
        "app.workers.parse",
        "app.workers.embed",
        "app.workers.prices",
        "app.workers.events",
    ],
)

celery_app.conf.update(
    task_queues=[_stage_queue(stage) for stage in STAGES],
    # Exact names are matched before patterns.
    task_routes={
        "collect.download_document": {"queue": "download"},
        "collect.*": {"queue": "collect"},
        "parse.*": {"queue": "parse"},
        "embed.*": {"queue": "embed"},
    },
    task_default_queue="collect",
    # Acknowledge only after the task finishes: if the worker dies mid-task, the
    # message goes back to the queue instead of being lost.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # A task that fails for good is rejected (not acknowledged), which makes
    # RabbitMQ route it to the dead letter queue.
    task_acks_on_failure_or_timeout=False,
    # Each worker process takes one message at a time: long tasks don't hold
    # messages that an idle worker could be running.
    worker_prefetch_multiplier=1,
    # Job progress lives in Postgres (ingestion_jobs), so no result backend.
    task_ignore_result=True,
    worker_hijack_root_logger=False,
    broker_connection_retry_on_startup=True,
    timezone="America/Sao_Paulo",
    beat_schedule={
        # CVM publishes new filings every day; collecting the current year picks them up.
        "daily-collection": {
            "task": "collect.scheduled_collection",
            "schedule": crontab(hour=7, minute=0),
        },
        # B3 publishes each session's COTAHIST in the evening. After the daily
        # collection, which fills the delivery dates of new filings.
        "daily-prices": {
            "task": "collect.sync_prices",
            "schedule": crontab(hour=7, minute=30),
        },
        # Macro events: Copom meetings and GDELT news volume (oil and dollar shocks
        # come from the prices above).
        "daily-events": {
            "task": "collect.sync_events",
            "schedule": crontab(hour=7, minute=45),
        },
    },
)


@celeryd_init.connect
@beat_init.connect
def init_observability(**_kwargs) -> None:
    """Runs only in worker/beat processes. The API also imports this module (to publish
    jobs) and has its own setup, so nothing here may run at import time."""
    configure_logging(settings.log_level, json_logs=not settings.is_local)
    init_sentry(settings, component="worker")  # Celery integration is enabled automatically


@worker_ready.connect
def declare_dead_letter_queues(sender, **_kwargs) -> None:
    """A worker only declares the queues it consumes; the dead letter ones must exist too,
    otherwise RabbitMQ drops the rejected messages."""
    with sender.app.connection_for_write() as connection:
        for stage in STAGES:
            _dead_letter_queue(stage).bind(connection).declare()
    log.info("dead_letter_queues_declared", stages=STAGES)
