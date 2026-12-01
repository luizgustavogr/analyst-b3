"""Operations tool for the dead letter queues (<queue>.dead).

    python -m app.workers.dlq list collect           # what is stuck (nothing is removed)
    python -m app.workers.dlq replay download        # send back to the original queue
    python -m app.workers.dlq replay download --limit 10
    python -m app.workers.dlq purge collect --yes    # discard for good

Replaying publishes the message to the original queue FIRST and only then
removes it from the dead letter queue. A crash in between leaves the message
in both places, which is harmless because every task is idempotent; the
opposite order could lose it ("at least once" delivery).

This is an operations command, not an API route: the queues are internal
plumbing and the API has no authentication.
"""

import argparse
import sys
from dataclasses import dataclass
from typing import Any

from kombu import Connection, Queue

from app.core.config import get_settings
from app.workers.celery_app import STAGES


@dataclass
class DeadMessage:
    task: str
    task_id: str
    args: Any
    retries: int
    deaths: int  # how many times RabbitMQ dead-lettered it


def _connection() -> Connection:
    return Connection(get_settings().rabbitmq_url)


def _describe(message) -> DeadMessage:
    headers = message.headers or {}
    deaths = sum(d.get("count", 1) for d in headers.get("x-death", []))
    body = message.decode()  # Celery protocol 2: [args, kwargs, embed]
    return DeadMessage(
        task=headers.get("task", "?"),
        task_id=headers.get("id", "?"),
        args=body[0] if isinstance(body, list | tuple) and body else body,
        retries=headers.get("retries", 0),
        deaths=deaths,
    )


def list_dead(stage: str, limit: int = 100) -> list[DeadMessage]:
    """Reads without removing: messages are fetched unacknowledged, and closing the
    channel hands them all back to the queue."""
    with _connection() as conn:
        channel = conn.channel()
        dead = Queue(f"{stage}.dead", no_declare=True).bind(channel)
        messages = []
        for _ in range(limit):
            message = dead.get(no_ack=False, accept=["json"])
            if message is None:
                break
            messages.append(_describe(message))
        channel.close()
    return messages


def replay(stage: str, limit: int | None = None) -> int:
    """Moves dead messages back to their original queue. Returns how many."""
    replayed = 0
    with _connection() as conn:
        channel = conn.channel()
        dead = Queue(f"{stage}.dead", no_declare=True).bind(channel)
        producer = conn.Producer(channel=channel)
        while limit is None or replayed < limit:
            message = dead.get(no_ack=False, accept=["json"])
            if message is None:
                break
            headers = dict(message.headers or {})
            headers.pop("x-death", None)  # RabbitMQ's dead-letter history
            # A fresh set of attempts: otherwise a message that used all its retries
            # would go straight back to the dead letter queue on its first failure.
            headers["retries"] = 0
            producer.publish(
                message.body,
                exchange=stage,
                routing_key=stage,
                headers=headers,
                content_type=message.content_type,
                content_encoding=message.content_encoding,
                correlation_id=message.properties.get("correlation_id"),
                delivery_mode=2,  # persistent
            )
            message.ack()  # only after it is safely back in the original queue
            replayed += 1
    return replayed


def purge(stage: str) -> int:
    with _connection() as conn:
        return conn.channel().queue_purge(f"{stage}.dead") or 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.workers.dlq", description=__doc__)
    parser.add_argument("action", choices=["list", "replay", "purge"])
    parser.add_argument("queue", choices=STAGES, help="original queue name")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--yes", action="store_true", help="confirm purge")
    args = parser.parse_args(argv)

    if args.action == "list":
        messages = list_dead(args.queue, args.limit or 100)
        for m in messages:
            print(f"{m.task}  args={m.args}  retries={m.retries}  dead={m.deaths}x  id={m.task_id}")
        print(f"{len(messages)} message(s) in {args.queue}.dead")
    elif args.action == "replay":
        print(f"replayed {replay(args.queue, args.limit)} message(s) to {args.queue}")
    else:
        if not args.yes:
            print("purge discards the messages for good; run again with --yes", file=sys.stderr)
            return 1
        print(f"purged {purge(args.queue)} message(s) from {args.queue}.dead")
    return 0


if __name__ == "__main__":
    sys.exit(main())
