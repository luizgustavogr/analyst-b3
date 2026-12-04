"""Collection stage against a real Postgres: what the pipeline promises about the data.

CVM and S3 are faked (see conftest.py); the SQL (upserts, version flags,
duplicate detection) is the real thing.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.cvm import client as urls
from app.db.models import (
    Company,
    Document,
    DocumentStatus,
    FinancialStatement,
    IngestionJob,
    JobStatus,
    StatementLayout,
)
from app.workers import collect
from tests.integration.conftest import FakeCvm, FakeStorage, latin1_zip

SETTINGS = get_settings()

# ---------------------------------------------------------------- sample CVM files

REGISTRY_HEADER = "CNPJ_CIA;DENOM_SOCIAL;DENOM_COMERC;CD_CVM;SETOR_ATIV;TP_MERC"
PETROBRAS = "33.000.167/0001-01;{name};PETROBRAS;009512;Petróleo e Gás;BOLSA"
ITAU = "60.872.504/0001-23;ITAÚ UNIBANCO HOLDING S.A.;ITAÚ;19348;Bancos;BOLSA"


def registry(petrobras_name: str = "PETRÓLEO BRASILEIRO S.A. - PETROBRAS") -> bytes:
    lines = [REGISTRY_HEADER, PETROBRAS.format(name=petrobras_name), ITAU]
    return "\n".join(lines).encode("latin-1")


IPE_HEADER = (
    "CNPJ_Companhia;Nome_Companhia;Codigo_CVM;Data_Referencia;Categoria;Tipo;Especie;Assunto;"
    "Data_Entrega;Tipo_Apresentacao;Protocolo_Entrega;Versao;Link_Download"
)
LINK = (
    "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx"
    "?numProtocolo=1&numSequencia={seq}&numVersao={version}"
)


def ipe_row(seq: int, version: int = 1, subject: str = "Desempenho 1T26", kind: str = "release"):
    category, type_ = {
        "release": ("Dados Econômico-Financeiros", "Press-release"),
        "fact": ("Fato Relevante", ""),
        "meeting": ("Assembleia", "AGO"),
        "presentation": ("Comunicado ao Mercado", "Apresentações a analistas/agentes do mercado"),
    }[kind]
    link = LINK.format(seq=seq, version=version)
    return (
        f"33.000.167/0001-01;PETROBRAS;9512;2026-03-31;{category};{type_};;{subject};"
        f"2026-05-11;AP;X;{version};{link}"
    )


def ipe_zip(*rows: str) -> bytes:
    return latin1_zip({"ipe_cia_aberta_2026.csv": "\n".join([IPE_HEADER, *rows])})


DRE_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;"
    "DT_INI_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)


def dfp_zip(version: int, net_income: str = "110605000") -> bytes:
    rows = [
        DRE_HEADER,
        f"x;2025-12-31;{version};PETROBRAS;009512;DRE;REAL;MIL;ÚLTIMO;2025-01-01;2025-12-31;"
        f"3.11;Lucro Líquido;{net_income};S",
        f"x;2025-12-31;{version};PETROBRAS;009512;DRE;REAL;MIL;PENÚLTIMO;2024-01-01;2024-12-31;"
        "3.11;Lucro Líquido;37009000;S",
    ]
    return latin1_zip({"dfp_cia_aberta_DRE_con_2025.csv": "\n".join(rows)})


def companies(db: Session) -> dict[str, int]:
    return dict(db.execute(select(Company.cvm_code, Company.id)).all())


def document(db: Session, source_id: str) -> Document:
    db.expire_all()  # the tasks commit through their own sessions
    return db.scalars(select(Document).where(Document.source_id == source_id)).one()


# ---------------------------------------------------------------- companies


def test_company_sync_is_idempotent_and_refreshes_data(db: Session, cvm: FakeCvm):
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    with cvm:
        collect.sync_companies(db, cvm)

    cvm.responses[urls.registry_url(SETTINGS)] = registry(petrobras_name="PETROBRAS (renamed)")
    with cvm:
        ids = collect.sync_companies(db, cvm)

    assert set(ids) == {"9512", "19348"}
    assert db.scalar(select(func.count()).select_from(Company)) == 2
    petrobras = db.scalars(select(Company).where(Company.cvm_code == "9512")).one()
    assert petrobras.name == "PETROBRAS (renamed)"
    assert petrobras.cnpj == "33000167000101"
    assert petrobras.tickers == ["PETR3", "PETR4"]
    itau = db.scalars(select(Company).where(Company.cvm_code == "19348")).one()
    assert (petrobras.statement_layout, itau.statement_layout) == (
        StatementLayout.INDUSTRIAL,
        StatementLayout.BANK,
    )


# ---------------------------------------------------------------- filings


def test_filings_are_registered_once_and_only_in_scope(db: Session, cvm: FakeCvm):
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    cvm.responses[urls.ipe_url(SETTINGS, 2026)] = ipe_zip(
        ipe_row(10), ipe_row(20, kind="fact", subject="Venda"), ipe_row(30, kind="meeting")
    )
    with cvm:
        ids = collect.sync_companies(db, cvm)
        assert collect.register_filings(db, cvm, 2026, ids) == 2
        collect.register_filings(db, cvm, 2026, ids)  # same file again

    docs = db.scalars(select(Document).order_by(Document.source_id)).all()
    assert [d.source_id for d in docs] == ["10", "20"]
    assert all(d.status == DocumentStatus.PENDING and d.is_latest for d in docs)


def test_refiling_moves_the_latest_flag_and_keeps_pipeline_progress(db: Session, cvm: FakeCvm):
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    cvm.responses[urls.ipe_url(SETTINGS, 2026)] = ipe_zip(ipe_row(10, version=1))
    with cvm:
        ids = collect.sync_companies(db, cvm)
        collect.register_filings(db, cvm, 2026, ids)

    first = document(db, "10")
    first.status = DocumentStatus.DOWNLOADED  # the pipeline already got further
    db.commit()

    # CVM publishes v2 of the same release, under a new sequence number.
    cvm.responses[urls.ipe_url(SETTINGS, 2026)] = ipe_zip(
        ipe_row(10, version=1), ipe_row(11, version=2)
    )
    with cvm:
        collect.register_filings(db, cvm, 2026, ids)

    v1, v2 = document(db, "10"), document(db, "11")
    assert (v1.is_latest, v2.is_latest) == (False, True)
    assert v1.status == DocumentStatus.DOWNLOADED  # metadata refresh never resets the status
    assert v2.version == 2


def test_year_not_published_yet_is_skipped(db: Session, cvm: FakeCvm):
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    with cvm:
        ids = collect.sync_companies(db, cvm)
        assert collect.register_filings(db, cvm, 2026, ids) == 0


# ---------------------------------------------------------------- statements


def test_statements_load_once_and_newest_version_wins(db: Session, cvm: FakeCvm):
    url = urls.statements_url(SETTINGS, "DFP", 2025)
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    cvm.responses[url] = dfp_zip(version=1)
    with cvm:
        ids = collect.sync_companies(db, cvm)
        assert collect.load_statements(db, cvm, "DFP", 2025, ids) == 2
        assert collect.load_statements(db, cvm, "DFP", 2025, ids) == 0  # idempotent

        cvm.responses[url] = dfp_zip(version=2, net_income="110000000")
        assert collect.load_statements(db, cvm, "DFP", 2025, ids) == 2

    rows = db.scalars(
        select(FinancialStatement).where(FinancialStatement.period_end == date(2025, 12, 31))
    ).all()
    latest = {row.version: row.is_latest for row in rows}
    assert latest == {1: False, 2: True}
    v2 = next(row for row in rows if row.version == 2)
    assert v2.value == Decimal("110000000000.00")  # "MIL" scaled to reais
    assert v2.period_start == date(2025, 1, 1)


def test_statements_not_published_yet_are_skipped(db: Session, cvm: FakeCvm):
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    with cvm:
        ids = collect.sync_companies(db, cvm)
        assert collect.load_statements(db, cvm, "ITR", 2026, ids) == 0


# ---------------------------------------------------------------- downloads


def _register(db: Session, cvm: FakeCvm, *rows: str) -> None:
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    cvm.responses[urls.ipe_url(SETTINGS, 2026)] = ipe_zip(*rows)
    with cvm:
        ids = collect.sync_companies(db, cvm)
        collect.register_filings(db, cvm, 2026, ids)


def test_download_stores_the_pdf_and_marks_it_downloaded(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    _register(db, cvm, ipe_row(10))
    doc = document(db, "10")
    cvm.responses[doc.source_url] = b"%PDF-1.6 release"

    collect.download_document(doc.id)

    doc = document(db, "10")
    assert doc.status == DocumentStatus.DOWNLOADED
    assert doc.storage_key == "ipe/9512/10.pdf"
    assert storage.objects[doc.storage_key] == b"%PDF-1.6 release"
    assert len(doc.content_hash) == 64


def test_download_queues_parsing_only_for_parsed_document_types(
    db: Session, cvm: FakeCvm, storage: FakeStorage, published
):
    _register(db, cvm, ipe_row(10), ipe_row(20, kind="presentation", subject="Teleconferência"))
    for source_id in ("10", "20"):
        cvm.responses[document(db, source_id).source_url] = f"%PDF-1.6 {source_id}".encode()
        collect.download_document(document(db, source_id).id)

    # The release is parsed; the analyst presentation is collected but not parsed.
    assert published == [("parse.document", [document(db, "10").id])]


def test_identical_file_is_stored_once_and_marked_duplicate(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    _register(db, cvm, ipe_row(10, version=1), ipe_row(11, version=2))
    for source_id in ("10", "11"):
        cvm.responses[document(db, source_id).source_url] = b"%PDF-1.6 same bytes"

    collect.download_document(document(db, "10").id)
    collect.download_document(document(db, "11").id)

    original, copy = document(db, "10"), document(db, "11")
    assert copy.status == DocumentStatus.DUPLICATE
    assert copy.duplicate_of_id == original.id
    assert copy.storage_key == original.storage_key
    assert copy.content_hash is None
    assert copy.error is None  # a duplicate is not an error
    assert len(storage.objects) == 1


# ---------------------------------------------------------------- searchable_documents


def searchable(db: Session) -> list[str]:
    db.expire_all()
    return sorted(db.scalars(text("SELECT source_id FROM searchable_documents")).all())


def _download_all(db: Session, cvm: FakeCvm, files: dict[str, bytes]) -> None:
    for source_id, content in files.items():
        cvm.responses[document(db, source_id).source_url] = content
        collect.download_document(document(db, source_id).id)


def test_latest_version_that_is_a_duplicate_keeps_the_original_searchable(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    # The real Petrobras 1T26 case: v2 re-filed with the very same file as v1.
    _register(db, cvm, ipe_row(10, version=1), ipe_row(11, version=2))
    _download_all(db, cvm, {"10": b"%PDF-1.6 same", "11": b"%PDF-1.6 same"})

    assert document(db, "10").is_latest is False
    assert searchable(db) == ["10"]  # v1 holds the content of the latest version


def test_corrected_refiling_replaces_the_old_version(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    _register(db, cvm, ipe_row(10, version=1), ipe_row(11, version=2))
    _download_all(db, cvm, {"10": b"%PDF-1.6 old", "11": b"%PDF-1.6 corrected"})

    assert searchable(db) == ["11"]


def test_old_version_duplicated_by_nothing_current_stays_hidden(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    # v1 and v2 identical, then a corrected v3: neither v1 nor its copy is current.
    _register(db, cvm, ipe_row(10, version=1), ipe_row(11, version=2), ipe_row(12, version=3))
    _download_all(db, cvm, {"10": b"%PDF-1.6 a", "11": b"%PDF-1.6 a", "12": b"%PDF-1.6 b"})

    assert searchable(db) == ["12"]


def test_non_pdf_answer_fails_without_storing(db: Session, cvm: FakeCvm, storage: FakeStorage):
    _register(db, cvm, ipe_row(10))
    doc = document(db, "10")
    cvm.responses[doc.source_url] = b"<html>maintenance</html>"

    collect.download_document(doc.id)

    doc = document(db, "10")
    assert doc.status == DocumentStatus.FAILED
    assert "not a PDF" in doc.error
    assert storage.objects == {}


def test_download_of_an_already_processed_document_is_a_no_op(
    db: Session, cvm: FakeCvm, storage: FakeStorage
):
    _register(db, cvm, ipe_row(10))
    doc = document(db, "10")
    cvm.responses[doc.source_url] = b"%PDF-1.6 release"
    collect.download_document(doc.id)
    requests_before = len(cvm.requested)

    collect.download_document(doc.id)  # e.g. the same message delivered twice

    assert len(cvm.requested) == requests_before


# ---------------------------------------------------------------- the whole job


def test_collection_job_end_to_end(db: Session, cvm: FakeCvm, queued: list[int]):
    cvm.responses[urls.registry_url(SETTINGS)] = registry()
    cvm.responses[urls.ipe_url(SETTINGS, 2026)] = ipe_zip(ipe_row(10), ipe_row(20, kind="fact"))
    # Neither DFP nor ITR for 2026 is served: "not published yet" must not fail the job.
    job = IngestionJob(job_type="collect", payload={"years": [2026]})
    db.add(job)
    db.commit()

    collect.run_collection(str(job.id))

    db.expire_all()
    job = db.get(IngestionJob, job.id)
    assert job.status == JobStatus.SUCCEEDED
    assert job.attempts == 1
    assert job.finished_at is not None
    assert job.payload["result"] == {
        "companies": 2,
        "filings_in_scope": 2,
        "statement_rows_inserted": 0,
        "downloads_queued": 2,
        "parses_queued": 0,
        "embeds_queued": 0,
    }
    assert sorted(queued) == sorted(db.scalars(select(Document.id)).all())


def test_finished_job_delivered_again_does_nothing(db: Session, cvm: FakeCvm, queued: list[int]):
    job = IngestionJob(job_type="collect", payload={"years": [2026]}, status=JobStatus.SUCCEEDED)
    db.add(job)
    db.commit()

    collect.run_collection(str(job.id))

    assert cvm.requested == []


def test_unknown_job_is_ignored(db: Session, cvm: FakeCvm):
    collect.run_collection(str(uuid.uuid4()))

    assert cvm.requested == []
