from datetime import date

from app.embedding.context import (
    ChunkContext,
    embedding_signature,
    header,
    passage_text,
    quarter_label,
)

CTX = ChunkContext(
    company="PETRÓLEO BRASILEIRO S.A. - PETROBRAS",
    ticker="PETR3",
    doc_type="Press-release",
    title="Desempenho 2T26",
    reference_date=date(2026, 6, 30),
)


def test_quarter_label_follows_brazilian_filings():
    assert quarter_label(date(2026, 3, 31)) == "1T26"
    assert quarter_label(date(2026, 6, 30)) == "2T26"
    assert quarter_label(date(2025, 12, 31)) == "4T25"


def test_header_names_company_ticker_document_and_period():
    assert header(CTX) == (
        "PETRÓLEO BRASILEIRO S.A. - PETROBRAS (PETR3) | Press-release | Desempenho 2T26 | "
        "30/06/2026 (2T26)"
    )


def test_header_skips_a_title_that_only_repeats_the_type():
    ctx = ChunkContext("VALE S.A.", "VALE3", "Fato Relevante", "Fato Relevante", date(2026, 7, 30))

    assert header(ctx) == "VALE S.A. (VALE3) | Fato Relevante | 30/07/2026 (3T26)"


def test_passage_text_with_and_without_header():
    content = "|Lucro líquido|15.653|"

    assert passage_text(content, CTX, with_header=False) == content
    assert passage_text(content, CTX, with_header=True).endswith(f"\n{content}")


def test_signature_records_everything_that_changes_the_vector():
    with_header = embedding_signature("intfloat/multilingual-e5-base", "onnx/model.onnx", True)
    without = embedding_signature("intfloat/multilingual-e5-base", "onnx/model.onnx", False)

    assert with_header == "intfloat/multilingual-e5-base/onnx/model.onnx/ctx1"
    assert without.endswith("/noctx")
    assert len(with_header) <= 100  # chunks.embedding_model is VARCHAR(100)
