"""Synthetic data for the end-to-end tests (frontend/e2e) in an empty database.

The pages the browser tests open need a year of prices (the market network and the
macro events), a covered company with filings (the impact page) and a Copom meeting.
The same synthetic market as the integration tests (tests/integration/test_network.py),
with an oil shock, an iron ore shock and a material fact Petrobras delivered.

    docker compose run --rm dev python -m tests.e2e_seed

Refuses a database that already has prices: it is for CI's empty database, never for
yours (the e2e tests also run, read-only, against your real data).
"""

import sys
from datetime import date

from sqlalchemy import func, select

from app.db.models import CopomMeeting, DailyPrice
from app.db.session import SessionLocal
from tests.integration.test_impact import add_company, add_filing
from tests.integration.test_network import add_market
from tests.test_impact_study import sessions

SESSIONS = 260
OIL_SHOCK, ORE_SHOCK, COPOM, FILING = 200, 230, 180, 220


def seed() -> list[date]:
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(DailyPrice)):
            raise SystemExit("daily_prices is not empty: e2e_seed only fills an empty database")
        days = sessions(SESSIONS)
        add_market(db, days, oil_shock_at=OIL_SHOCK, ore_shock_at=ORE_SHOCK)
        petro = add_company(db)
        add_filing(db, petro, "e2e-1", "Fato Relevante", days[FILING])
        db.add(CopomMeeting(number=290, day=days[COPOM], title="Copom mantém a taxa Selic"))
        db.commit()
        return days


if __name__ == "__main__":
    days = seed()
    print(f"seeded {SESSIONS} sessions, {days[0]} to {days[-1]}", file=sys.stderr)
