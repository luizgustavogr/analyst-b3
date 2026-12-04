"""GET /companies: the covered companies at a glance, for the home page."""

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Company, Document, DocumentStatus, FinancialStatement
from app.main import app

client = TestClient(app)


def test_companies_count_only_searchable_documents(db: Session):
    petro = Company(
        cvm_code="9512", cnpj="33000167000101", name="PETROBRAS", tickers=["PETR3", "PETR4"]
    )
    vale = Company(cvm_code="4170", cnpj="33592510000154", name="VALE", tickers=["VALE3"])
    db.add_all([petro, vale])
    db.flush()

    def doc(source_id: str, status: DocumentStatus, ref: str) -> Document:
        return Document(
            company_id=petro.id,
            source="ipe",
            source_id=source_id,
            doc_type="Press-release",
            reference_date=ref,
            source_url=f"https://www.rad.cvm.gov.br/{source_id}",
            status=status,
        )

    db.add_all(
        [
            doc("1", DocumentStatus.EMBEDDED, "2026-03-31"),
            doc("2", DocumentStatus.EMBEDDED, "2026-06-30"),
            doc("3", DocumentStatus.FAILED, "2026-09-30"),  # not searchable: not counted
        ]
    )
    db.add(
        FinancialStatement(
            company_id=petro.id,
            report_type="ITR",
            statement="DRE",
            consolidated=True,
            reference_date=date(2026, 9, 30),
            period_start=date(2026, 7, 1),
            period_end=date(2026, 9, 30),
            account_code="3.11",
            account_name="Lucro",
            value=1,
        )
    )
    db.commit()

    body = {c["name"]: c for c in client.get("/companies").json()}

    assert body["PETROBRAS"]["tickers"] == ["PETR3", "PETR4"]
    assert body["PETROBRAS"]["documents"] == 2
    assert body["PETROBRAS"]["latest_filing"] == str(date(2026, 6, 30))
    assert body["VALE"]["documents"] == 0
    assert body["VALE"]["latest_filing"] is None
    assert body["PETROBRAS"]["latest_period"] == str(date(2026, 9, 30))
    assert body["VALE"]["latest_period"] is None
