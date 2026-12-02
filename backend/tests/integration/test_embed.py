"""Embedding stage against real Postgres (pgvector). The encoder is faked in most tests:
they check the pipeline (what is embedded, when, how it's saved), not the model.
One test at the end runs the real model."""

from datetime import date

import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Company, Document, DocumentStatus
from app.workers import embed, reparse


class FakeEncoder:
    """Deterministic unit vectors; remembers the texts it was given."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        self.texts.extend(texts)
        rng = np.random.default_rng(len(texts))
        vectors = rng.normal(size=(len(texts), 768)).astype(np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


@pytest.fixture
def encoder(monkeypatch) -> FakeEncoder:
    fake = FakeEncoder()
    monkeypatch.setattr(embed, "get_encoder", lambda: fake)
    return fake


def make_parsed(
    db: Session,
    *,
    chunks: tuple[str, ...] = ("Lucro líquido de R$ 15,6 bilhões.", "|Dívida bruta|68|"),
    status: DocumentStatus = DocumentStatus.PARSED,
    failed_stage: str | None = None,
    is_latest: bool = True,
    source_id: str = "1",
) -> Document:
    company = db.scalar(select(Company).where(Company.cvm_code == "9512"))
    if company is None:
        company = Company(
            cvm_code="9512", cnpj="33000167000101", name="PETROBRAS", tickers=["PETR3"]
        )
        db.add(company)
        db.flush()
    doc = Document(
        company_id=company.id,
        source="ipe",
        source_id=source_id,
        doc_type="Press-release",
        title="Desempenho 4T25",
        reference_date=date(2025, 12, 31),
        source_url=f"https://rad.example/{source_id}",
        storage_key=f"ipe/9512/{source_id}.pdf",
        status=status,
        failed_stage=failed_stage,
        is_latest=is_latest,
    )
    db.add(doc)
    db.flush()
    db.add_all(
        Chunk(document_id=doc.id, chunk_index=i, content=c, page_start=1, page_end=1)
        for i, c in enumerate(chunks)
    )
    db.commit()
    return doc


def reload(db: Session, doc: Document) -> Document:
    db.expire_all()
    return db.get(Document, doc.id)


def vectors_of(db: Session, doc: Document) -> list:
    return db.execute(
        select(Chunk.embedding, Chunk.embedding_model)
        .where(Chunk.document_id == doc.id)
        .order_by(Chunk.chunk_index)
    ).all()


def test_every_chunk_gets_a_vector_and_its_signature(db: Session, encoder):
    doc = make_parsed(db)

    embed.embed_document(doc.id)

    assert reload(db, doc).status == DocumentStatus.EMBEDDED
    rows = vectors_of(db, doc)
    assert len(rows) == 2
    assert all(len(v) == 768 for v, _ in rows)
    assert {sig for _, sig in rows} == {embed.current_signature()}


def test_context_header_goes_into_the_vector_but_not_into_the_chunk(db: Session, encoder):
    doc = make_parsed(db)

    embed.embed_document(doc.id)

    assert encoder.texts[0] == (
        "PETROBRAS (PETR3) | Press-release | Desempenho 4T25 | 31/12/2025 (4T25)\n"
        "Lucro líquido de R$ 15,6 bilhões."
    )
    stored = db.scalars(select(Chunk.content).where(Chunk.document_id == doc.id)).all()
    assert "PETROBRAS (PETR3)" not in " ".join(stored)  # chunks.content is untouched


def test_header_can_be_turned_off(db: Session, encoder, monkeypatch):
    monkeypatch.setattr(embed.settings, "embedding_context_header", False)
    doc = make_parsed(db)

    embed.embed_document(doc.id)

    assert encoder.texts == ["Lucro líquido de R$ 15,6 bilhões.", "|Dívida bruta|68|"]
    assert vectors_of(db, doc)[0].embedding_model.endswith("/noctx")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": DocumentStatus.DOWNLOADED},  # not parsed yet
        {"status": DocumentStatus.EMBEDDED},  # already done (message delivered twice)
        {"is_latest": False},  # outdated version
    ],
    ids=["not-parsed", "already-embedded", "outdated-version"],
)
def test_documents_that_should_not_be_embedded_are_left_alone(db: Session, encoder, kwargs):
    doc = make_parsed(db, **kwargs)
    status_before = doc.status

    embed.embed_document(doc.id)

    assert reload(db, doc).status == status_before
    assert encoder.texts == []


def test_document_without_chunks_fails_in_the_embed_stage(db: Session, encoder):
    doc = make_parsed(db, chunks=())

    embed.embed_document(doc.id)

    doc = reload(db, doc)
    assert (doc.status, doc.failed_stage) == (DocumentStatus.FAILED, "embed")


def test_encoder_error_fails_without_retrying(db: Session, monkeypatch):
    class Broken:
        def embed_passages(self, texts):
            raise RuntimeError("onnx exploded")

    monkeypatch.setattr(embed, "get_encoder", lambda: Broken())
    doc = make_parsed(db)

    embed.embed_document(doc.id)

    doc = reload(db, doc)
    assert (doc.status, doc.failed_stage) == (DocumentStatus.FAILED, "embed")
    assert "onnx exploded" in doc.error


def test_vectors_are_discarded_if_the_document_was_reparsed_meanwhile(db: Session, monkeypatch):
    """Re-parsing replaces the chunks while the vectors are being computed: saving them
    would attach vectors to text they weren't computed from."""
    doc = make_parsed(db)

    class ReparsedMeanwhile(FakeEncoder):
        def embed_passages(self, texts):
            vectors = super().embed_passages(texts)
            with embed.SessionLocal() as other:
                for chunk in other.scalars(select(Chunk).where(Chunk.document_id == doc.id)):
                    other.delete(chunk)
                other.flush()  # like a real re-parse: old chunks out, then new ones in
                other.add(
                    Chunk(
                        document_id=doc.id, chunk_index=0, content="novo", page_start=1, page_end=1
                    )
                )
                other.commit()
            return vectors

    monkeypatch.setattr(embed, "get_encoder", lambda: ReparsedMeanwhile())

    embed.embed_document(doc.id)

    assert reload(db, doc).status == DocumentStatus.PARSED
    assert all(v is None for v, _ in vectors_of(db, doc))


def test_failed_embedding_can_be_retried(db: Session, encoder):
    doc = make_parsed(db, status=DocumentStatus.FAILED, failed_stage="embed")

    embed.embed_document(doc.id)

    doc = reload(db, doc)
    assert (doc.status, doc.failed_stage) == (DocumentStatus.EMBEDDED, None)


def test_sweep_finds_only_parsed_searchable_documents(db: Session):
    waiting = make_parsed(db, source_id="1")
    make_parsed(db, source_id="2", status=DocumentStatus.EMBEDDED)
    make_parsed(db, source_id="3", is_latest=False)

    assert embed.pending_embed_ids(db) == [waiting.id]


def test_reparse_includes_embedded_documents(db: Session, published):
    doc = make_parsed(db, status=DocumentStatus.EMBEDDED)

    assert reparse.reparse(db) == [doc.id]
    assert reload(db, doc).status == DocumentStatus.DOWNLOADED


# ---------------------------------------------------------------- the real model


def test_real_model_ranks_the_relevant_passage_first():
    """Guard for the real encoder (downloads ~1.1 GB on first run, then cached)."""
    from app.embedding.encoder import get_encoder

    encoder = get_encoder()
    passages = encoder.embed_passages(
        [
            "A Petrobras registrou lucro líquido de R$ 15,6 bilhões no quarto trimestre.",
            "A WEG inaugurou uma nova fábrica de motores elétricos em Santa Catarina.",
        ]
    )
    query = encoder.embed_queries(["Qual foi o lucro da Petrobras no 4T25?"])[0]

    assert np.allclose(np.linalg.norm(passages, axis=1), 1.0, atol=1e-5)
    similarity = passages @ query
    assert similarity[0] > similarity[1]
