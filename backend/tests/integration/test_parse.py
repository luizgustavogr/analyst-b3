"""Parsing stage against real Postgres, real PDFs (generated here) and the real tokenizer."""

from datetime import date

import pymupdf
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Company, Document, DocumentStatus
from app.workers import parse
from tests.integration.conftest import FakeStorage

RELEASE_TEXT = [
    "Petrobras registra lucro líquido de R$ 15,6 bilhões no 4T25. "
    "A produção de óleo e gás atingiu 2,9 milhões de barris por dia.",
    "Endividamento: a dívida bruta encerrou o trimestre em US$ 68 bilhões, "
    "em linha com a meta do plano estratégico.",
]


def make_pdf(*pages: str) -> bytes:
    doc = pymupdf.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), content, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def storage(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(parse, "get_storage", lambda: fake)
    return fake


def make_doc(
    db: Session,
    storage: FakeStorage,
    pdf: bytes,
    *,
    source_id: str = "1",
    doc_type: str = "Press-release",
    is_latest: bool = True,
    status: DocumentStatus = DocumentStatus.DOWNLOADED,
    failed_stage: str | None = None,
) -> Document:
    company = db.scalar(select(Company).where(Company.cvm_code == "9512"))
    if company is None:
        company = Company(cvm_code="9512", cnpj="33000167000101", name="PETROBRAS")
        db.add(company)
        db.flush()
    key = f"ipe/9512/{source_id}.pdf"
    storage.objects[key] = pdf
    doc = Document(
        company_id=company.id,
        source="ipe",
        source_id=source_id,
        doc_type=doc_type,
        reference_date=date(2025, 12, 31),
        source_url=f"https://rad.example/{source_id}",
        storage_key=key,
        status=status,
        is_latest=is_latest,
        failed_stage=failed_stage,
    )
    db.add(doc)
    db.commit()
    return doc


def reload(db: Session, doc: Document) -> Document:
    db.expire_all()
    return db.get(Document, doc.id)


def chunks_of(db: Session, doc: Document) -> list[Chunk]:
    return db.scalars(
        select(Chunk).where(Chunk.document_id == doc.id).order_by(Chunk.chunk_index)
    ).all()


def test_pdf_becomes_chunks_with_pages_and_real_token_counts(db: Session, storage):
    doc = make_doc(db, storage, make_pdf(*RELEASE_TEXT))

    parse.parse_document(doc.id)

    doc = reload(db, doc)
    assert doc.status == DocumentStatus.PARSED
    assert doc.page_count == 2
    chunks = chunks_of(db, doc)
    text = " ".join(c.content for c in chunks)
    assert "15,6 bilhões" in text and "dívida bruta" in text
    assert chunks[0].page_start == 1 and chunks[-1].page_end == 2
    assert all(0 < c.token_count <= 400 for c in chunks)


def test_parsing_again_replaces_chunks_instead_of_duplicating(db: Session, storage):
    doc = make_doc(db, storage, make_pdf(*RELEASE_TEXT))
    parse.parse_document(doc.id)
    first = len(chunks_of(db, doc))

    reload(db, doc).status = DocumentStatus.DOWNLOADED  # e.g. a retry
    db.commit()
    parse.parse_document(doc.id)

    assert len(chunks_of(db, doc)) == first


@pytest.mark.parametrize(
    "kwargs",
    [
        {"doc_type": "Apresentações a analistas/agentes do mercado"},  # type not parsed
        {"is_latest": False},  # outdated version: not in searchable_documents
        {"status": DocumentStatus.PARSED},  # already done (message delivered twice)
    ],
    ids=["presentation", "outdated-version", "already-parsed"],
)
def test_documents_that_should_not_be_parsed_are_left_alone(db: Session, storage, kwargs):
    doc = make_doc(db, storage, make_pdf(*RELEASE_TEXT), **kwargs)
    status_before = doc.status

    parse.parse_document(doc.id)

    assert reload(db, doc).status == status_before
    assert db.scalar(select(func.count()).select_from(Chunk)) == 0


def test_unreadable_pdf_fails_without_retrying(db: Session, storage):
    doc = make_doc(db, storage, b"%PDF-1.4 this is not really a pdf")

    parse.parse_document(doc.id)  # returns normally: no retry, no exception

    doc = reload(db, doc)
    assert doc.status == DocumentStatus.FAILED
    assert doc.error.startswith("parse failed")


def test_pdf_without_text_fails_with_a_clear_reason(db: Session, storage):
    doc = make_doc(db, storage, make_pdf("", ""))

    parse.parse_document(doc.id)

    doc = reload(db, doc)
    assert doc.status == DocumentStatus.FAILED
    assert "no extractable text" in doc.error


def test_failed_parse_can_be_retried(db: Session, storage):
    """A failed document with a stored file failed in parsing, so parsing it again is
    allowed (e.g. a message replayed from the dead letter queue)."""
    doc = make_doc(
        db, storage, make_pdf(*RELEASE_TEXT), status=DocumentStatus.FAILED, failed_stage="parse"
    )

    parse.parse_document(doc.id)

    assert reload(db, doc).status == DocumentStatus.PARSED


def test_sweep_finds_only_documents_waiting_for_parsing(db: Session, storage):
    pdf = make_pdf(*RELEASE_TEXT)
    waiting = make_doc(db, storage, pdf, source_id="1")
    make_doc(
        db, storage, pdf, source_id="2", doc_type="Apresentações a analistas/agentes do mercado"
    )
    make_doc(db, storage, pdf, source_id="3", is_latest=False)
    make_doc(db, storage, pdf, source_id="4", status=DocumentStatus.PARSED)

    assert parse.pending_parse_ids(db) == [waiting.id]


# ---------------------------------------------------------------- re-parse command


def test_reparse_sends_parsed_documents_back_and_keeps_old_chunks_meanwhile(
    db: Session, storage, published
):
    from app.workers import reparse

    pdf = make_pdf(*RELEASE_TEXT)
    release = make_doc(db, storage, pdf, source_id="1")
    fact = make_doc(db, storage, pdf, source_id="2", doc_type="Fato Relevante")
    waiting = make_doc(db, storage, pdf, source_id="3")
    for doc in (release, fact):
        parse.parse_document(doc.id)
    waiting_status = reload(db, waiting).status
    chunks_before = len(chunks_of(db, release))

    ids = reparse.reparse(db, doc_type="Press-release")

    assert ids == [release.id]  # only parsed documents of that type
    assert published[-1] == ("parse.document", [release.id])
    assert reload(db, release).status == DocumentStatus.DOWNLOADED
    assert len(chunks_of(db, release)) == chunks_before  # search keeps working
    assert reload(db, fact).status == DocumentStatus.PARSED
    assert reload(db, waiting).status == waiting_status


def test_reparse_dry_run_changes_nothing(db: Session, storage, published, capsys):
    from app.workers import reparse

    doc = make_doc(db, storage, make_pdf(*RELEASE_TEXT))
    parse.parse_document(doc.id)
    published.clear()  # parsing queued the embedding; only the dry run matters here

    assert reparse.main(["--dry-run"]) == 0

    assert "would re-parse 1 document(s), 2 page(s)" in capsys.readouterr().out
    assert reload(db, doc).status == DocumentStatus.PARSED
    assert published == []
