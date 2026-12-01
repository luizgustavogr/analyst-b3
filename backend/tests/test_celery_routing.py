from app.workers.celery_app import celery_app


def queue_of(task_name: str) -> str:
    return celery_app.amqp.router.route({}, task_name)["queue"].name


def test_downloads_have_their_own_queue_so_jobs_never_wait_behind_them():
    assert queue_of("collect.download_document") == "download"
    assert queue_of("collect.run_collection") == "collect"
    assert queue_of("collect.scheduled_collection") == "collect"
    assert queue_of("parse.document") == "parse"


def test_every_queue_dead_letters_to_its_own_dlq():
    for queue in celery_app.conf.task_queues:
        assert queue.queue_arguments["x-dead-letter-routing-key"] == f"{queue.name}.dead"
