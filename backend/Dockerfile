# uv, pinned (not :latest) so a build is repeatable. A stage of its own, because
# Dependabot updates images named in FROM lines, not in COPY --from.
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

# ---- base: Python + uv + dependency manifests (shared by every target) ----
FROM python:3.15-slim AS base

# uv copied from the official image: installs dependencies much faster than pip.
COPY --from=uv /uv /uvx /bin/

WORKDIR /app

# The virtualenv lives outside /app, so the dev target can mount the source
# code over /app without hiding the installed dependencies.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Dependencies first, code second: if only the code changes,
# Docker reuses the cached dependency layer (much faster builds).
COPY pyproject.toml uv.lock ./

# ---- dev: adds test/lint tools; the source code is mounted as a volume ----
FROM base AS dev
RUN uv sync --frozen --no-install-project
CMD ["bash"]

# ---- runtime: lean production image, code baked in, no dev tools ----
FROM base AS runtime
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
# Unprivileged user: a compromised process can't change the image or the system.
RUN useradd --create-home --uid 1000 app
USER app
# Owned by "app", so the hf_cache volume mounted here is writable by the worker.
RUN mkdir -p /home/app/.cache/huggingface
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
