"""Shared test setup.

Every test runs against a separate database (<name>_test), never the one used
for development. The URL is swapped here, before any app module reads the
settings, because the engine is created once at import time.
"""

import os

from sqlalchemy.engine import make_url

_dev_url = make_url(
    os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://analista:analista@localhost:5432/analista_b3"
    )
)
if not _dev_url.database.endswith("_test"):
    os.environ["DATABASE_URL"] = _dev_url.set(
        database=f"{_dev_url.database}_test"
    ).render_as_string(hide_password=False)

# Routes that change state require X-Admin-Token (app/api/security.py). Tests run with
# a known token; clients that call those routes send ADMIN_HEADERS.
os.environ.setdefault("ADMIN_TOKEN", "test-admin-token")
# Market data is off by default (dados-b3 terms); tests use a fake provider with it on.
os.environ["MARKET_DATA_ENABLED"] = "true"
ADMIN_HEADERS = {"X-Admin-Token": os.environ["ADMIN_TOKEN"]}
