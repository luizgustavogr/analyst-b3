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
├── docker-compose.yml   # Postgres, RabbitMQ, migrations and API
├── .env.example         # copy to .env
└── backend/
    ├── app/
    │   ├── api/         # FastAPI routes
    │   ├── core/        # configuration, logging, Sentry
    │   ├── db/          # database connection and models
    │   ├── llm/         # LLM interface + Gemini            (upcoming sprints)
    │   ├── rag/         # LangChain lives only here          (upcoming sprints)
    │   └── workers/     # Celery: collection, parsing, embedding (upcoming sprints)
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

After changing dependencies in `pyproject.toml`, refresh the lockfile and rebuild:

```bash
docker compose run --rm dev uv lock
docker compose build
```
