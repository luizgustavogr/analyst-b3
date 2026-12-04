"""The covered companies at a glance, for the home page: what can be asked about each.

Read-only and cheap (two aggregates over our own tables): no LLM call, no quota.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(tags=["companies"])

DbSession = Annotated[Session, Depends(get_db)]


class CompanyOut(BaseModel):
    tickers: list[str]  # every class, e.g. ["PETR3", "PETR4"]
    name: str
    documents: int  # searchable documents (embedded, latest version)
    latest_filing: date | None  # reference date of the newest searchable document
    latest_period: date | None  # end of the newest quarter with financial statements


@router.get("/companies")
def list_companies(db: DbSession) -> list[CompanyOut]:
    rows = db.execute(
        text(
            """
            SELECT co.tickers, co.name,
                   count(s.id) AS documents,
                   max(s.reference_date) AS latest_filing,
                   (SELECT max(cm.period_end) FROM company_metrics cm
                     WHERE cm.ticker = co.tickers[1]) AS latest_period
              FROM companies co
              LEFT JOIN searchable_documents s
                ON s.company_id = co.id AND s.status = 'embedded'
             GROUP BY co.id
             ORDER BY co.name
            """
        )
    ).all()
    return [
        CompanyOut(
            tickers=r.tickers,
            name=r.name,
            documents=r.documents,
            latest_filing=r.latest_filing,
            latest_period=r.latest_period,
        )
        for r in rows
    ]
