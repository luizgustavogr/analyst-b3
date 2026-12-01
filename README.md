# Analyst B3

An assistant that answers questions about companies listed on B3 (the Brazilian stock exchange)
using the public filings published by CVM, Brazil's securities regulator (quarterly and annual
reports, investor relations releases), always citing the source document and page.

Architecture and system design decisions: [decision document](https://claude.ai/artifact/4WDqYD8NGgC6wAPGguwakd) (in Portuguese)

## Stack

Python 3.12 · FastAPI · PostgreSQL + pgvector · RabbitMQ + Celery · LangChain ·
Gemini (generation) · multilingual-e5-base (local embeddings) · Sentry · Docker

## Structure

```
analista-b3/
├── docker-compose.yml   # Postgres, RabbitMQ, SeaweedFS, migrations, API, workers, scheduler
├── .env.example         # copy to .env
└── backend/
    ├── app/
    │   ├── api/         # FastAPI routes
    │   ├── core/        # configuration, logging, Sentry
    │   ├── cvm/         # CVM open data: URLs, download, CSV parsing, collection scope
    │   ├── db/          # database connection and models
    │   ├── storage/     # S3-compatible object storage (the PDFs)
    │   ├── workers/     # Celery: collection (parsing and embedding in upcoming sprints)
    │   ├── llm/         # LLM interface + Gemini            (upcoming sprints)
    │   └── rag/         # LangChain lives only here          (upcoming sprints)
    ├── alembic/         # database migrations
    └── tests/
```

## Running

Prerequisites: [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
docker compose up --build
```

- API: http://localhost:8000/docs
- Health: http://localhost:8000/health and http://localhost:8000/health/ready
- RabbitMQ management UI: http://localhost:15672 (user/password from `.env`)

## Collecting data from CVM

```bash
curl -X POST localhost:8000/ingest -H 'content-type: application/json' -d '{"years": [2025, 2026]}'
# -> {"job_id": "...", "status": "queued"}
curl localhost:8000/jobs/<job_id>
```

Without a body, `/ingest` collects from `COLLECT_FIRST_YEAR` to the current year. The scheduler
(`beat`) also runs a collection of the current year every day at 07:00 (São Paulo time).

A job, for the companies in [`app/cvm/scope.py`](backend/app/cvm/scope.py):

1. updates the companies from CVM's registry;
2. registers the year's IPE filings (material facts, earnings releases, analyst presentations)
   as `pending` documents;
3. loads the structured DFP/ITR statements into `financial_statements` (values in reais);
4. queues one download per pending PDF, which goes to the S3 bucket and becomes `downloaded`.

Every step can be repeated safely: nothing is duplicated. Queues: `collect` (jobs) and `download`
(PDFs, rate limited). A task that keeps failing ends up in `<queue>.dead`, visible in the
RabbitMQ UI.

### Financial metrics

Never query `financial_statements` by account code directly: banks use a different chart of
accounts (net income is `3.11` for industrial companies and `3.09` for banks; `2.03` is equity for
one and financial liabilities for the other). Use the `company_metrics` view, which maps each
metric to the right accounts for each company's layout (declared in `app/cvm/scope.py`):

```sql
SELECT ticker, metric, months, value, source_report_types
  FROM company_metrics
 WHERE metric = 'lucro_liquido_controladores' AND period_end = '2025-12-31' AND consolidated;
```

The `metrics` table lists what exists and what each metric means. When a period appears in
several filings, the most recent one wins (it carries restatements); a metric missing any of its
accounts is not returned. `months` is 3 for a quarter, 6/9 for year to date, 12 for a year.

### Reprocessing failures

Documents (the business view):

```bash
curl 'localhost:8000/documents?status=failed'           # also ?ticker=PETR4, &limit, &offset
curl -X POST localhost:8000/documents/<id>/retry        # one document
curl -X POST localhost:8000/documents/retry-failed      # every failed document
```

Dead letter queues (operations; not exposed in the API):

```bash
docker compose run --rm dev python -m app.workers.dlq list collect     # nothing is removed
docker compose run --rm dev python -m app.workers.dlq replay download  # back to the queue
docker compose run --rm dev python -m app.workers.dlq purge collect --yes
```

Replayed messages get a fresh set of retries. A collection job that failed runs again; a
download that failed is downloaded again.

## Development

Everything runs inside Docker, through the `dev` service (no local Python needed).
It mounts `backend/` into the container, so files generated there show up locally.

```bash
docker compose run --rm dev pytest                       # tests
docker compose run --rm dev ruff check .                 # lint
docker compose run --rm dev ruff format .                # format
docker compose run --rm dev alembic upgrade head         # apply migrations
docker compose run --rm dev alembic revision --autogenerate -m "describe the change"
docker compose run --rm dev bash                         # shell inside the container
```

Tests come in two kinds:

- `tests/*.py`: unit tests, no database or network (`pytest tests --ignore=tests/integration`).
- `tests/integration/`: run against a real Postgres, in a separate `<database>_test` database
  created and migrated automatically, so development data is never touched. CVM and S3 are
  faked; the SQL is real.

After changing dependencies in `pyproject.toml`, refresh the lockfile and rebuild:

```bash
docker compose run --rm dev uv lock
docker compose build
```
