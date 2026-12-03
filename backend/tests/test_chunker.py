"""Chunking rules, with a word counter standing in for the tokenizer (1 word = 1 token)."""

from app.parsing.chunker import chunk_pages, page_blocks
from app.parsing.pdf import Page, clean


def words(text: str) -> int:
    return len(text.split())


def chunks(*pages: str, max_tokens: int = 40, overlap: int = 0):
    """Tiny-chunk merging off (min_tokens=0), so each test exercises one rule; the
    merge has its own tests below."""
    return chunk_pages(
        [Page(i + 1, md) for i, md in enumerate(pages)],
        max_tokens=max_tokens,
        overlap_tokens=overlap,
        count=words,
        min_tokens=0,
    )


TABLE = """TABELA 20 - RESULTADO
| R$ milhões | 4T25 | 3T25 |
|---|---|---|
| Receita | 127.371 | 120.000 |
| Lucro líquido | 15.653 | 32.000 |"""


def test_short_line_before_a_table_becomes_its_title():
    blocks = page_blocks(Page(1, TABLE), words)

    assert len(blocks) == 1
    assert blocks[0].kind == "table"
    assert blocks[0].title == "TABELA 20 - RESULTADO"


def test_table_that_fits_is_never_cut():
    (only,) = chunks(TABLE)

    assert "TABELA 20" in only.content
    assert "| Lucro líquido | 15.653 | 32.000 |" in only.content


def test_big_table_is_split_by_rows_repeating_title_and_header():
    rows = "\n".join(f"| Conta {i} | {i}.000 | {i}.500 |" for i in range(30))
    table = f"TABELA 7 - BALANÇO\n| R$ milhões | 2025 | 2024 |\n|---|---|---|\n{rows}"

    result = chunks(table, max_tokens=40)

    assert len(result) > 1
    for chunk in result:
        assert chunk.content.startswith("TABELA 7 - BALANÇO\n| R$ milhões | 2025 | 2024 |\n|---|")
        assert chunk.token_count <= 40
    all_rows = "\n".join(c.content for c in result)
    assert all(f"| Conta {i} |" in all_rows for i in range(30))  # no row lost


def test_long_paragraph_is_split_under_the_limit():
    paragraph = " ".join(f"palavra{i}." for i in range(100))

    result = chunks(paragraph, max_tokens=30)

    assert len(result) >= 4
    assert all(c.token_count <= 30 for c in result)


def test_small_blocks_are_packed_and_keep_their_page_range():
    result = chunks("Primeiro parágrafo curto.", "Segundo parágrafo curto.", max_tokens=40)

    (only,) = result
    assert (only.page_start, only.page_end) == (1, 2)
    assert "Primeiro" in only.content and "Segundo" in only.content


def test_heading_starts_a_new_chunk_once_the_current_one_is_half_full():
    body = " ".join(["texto"] * 25)
    result = chunks(f"{body}\n\n## Endividamento\n\nA dívida caiu.", max_tokens=40)

    assert len(result) == 2
    assert result[1].content.startswith("Endividamento")


def test_heading_is_not_left_alone_at_the_end_of_a_chunk():
    filler = " ".join(["texto"] * 15)
    next_section = " ".join(["detalhe"] * 20)
    result = chunks(f"{filler}\n\n## Investimentos\n\n{next_section}", max_tokens=30)

    assert not result[0].content.endswith("Investimentos")
    assert result[1].content.startswith("Investimentos")


def test_table_whose_header_alone_is_over_the_limit_is_split_as_text():
    """Real case: a 2-column 'table' in a material fact whose header row is a long
    paragraph. Repeating that header in every piece would never fit the limit."""
    long_header = " ".join(["justificativa"] * 60)
    table = f"| {long_header} | {long_header} |\n|---|---|\n| a | b |"

    result = chunks(table, max_tokens=40)

    assert all(c.token_count <= 40 for c in result)
    assert sum(c.content.count("justificativa") for c in result) >= 120  # nothing lost


def test_tiny_chunk_merges_into_the_next_one():
    """An orphan heading belongs with the content it introduces."""
    big = " ".join(["texto"] * 38)
    result = chunk_pages(
        [Page(1, f"{big}\n\n## Receitas e volumes\n\n{' '.join(['receita'] * 30)}")],
        max_tokens=40,
        overlap_tokens=0,
        count=words,
        min_tokens=5,
    )

    assert [c.content.split()[0] for c in result] == ["texto", "Receitas"]


def test_tiny_chunk_at_the_end_merges_into_the_previous_one():
    """A footnote or signature belongs with what came before it."""
    result = chunk_pages(
        [Page(1, " ".join(["texto"] * 20)), Page(2, "## Disclaimer")],
        max_tokens=40,
        overlap_tokens=0,
        count=words,
        min_tokens=5,
    )

    (only,) = result
    assert only.content.endswith("Disclaimer")
    assert (only.page_start, only.page_end) == (1, 2)


def test_tiny_chunk_stays_when_no_neighbor_has_room():
    full = " ".join(["texto"] * 40)
    result = chunk_pages(
        [Page(1, f"{full}\n\n## Nota\n\n{full}")],
        max_tokens=40,
        overlap_tokens=0,
        count=words,
        min_tokens=5,
    )

    assert [c.content for c in result][1] == "Nota"
    assert all(c.token_count <= 40 for c in result)


def test_no_chunk_ever_exceeds_the_limit():
    rows = "\n".join(f"| Linha {i} | {i} |" for i in range(50))
    page = f"# Título\n\n{' '.join(['a'] * 90)}\n\nTabela X\n| Item | Valor |\n|---|---|\n{rows}"

    result = chunks(page, page, max_tokens=25)

    assert all(c.token_count <= 25 for c in result)


def test_clean_separates_footnote_markers_from_words_and_numbers():
    # Real cases from the corpus.
    assert (
        clean("usuais depois do EBITDA<sup>12</sup>|(9,1)|")
        == "usuais depois do EBITDA (12)|(9,1)|"
    )
    assert clean("and interest rate swaps.<sup>5</sup> Including") == (
        "and interest rate swaps. (5) Including"
    )
    assert clean("|Caixas Eletrônicos<sup>(12)</sup>|38.878|") == "|Caixas Eletrônicos (12)|38.878|"


def test_clean_keeps_real_values_that_were_marked_as_superscript():
    assert clean("|-17%|<sup>4.009</sup>|11%|") == "|-17%|4.009|11%|"
    assert clean("Thursday 20<sup>th</sup> , 2025") == "Thursday 20th , 2025"


def test_clean_unwraps_formatting_tags_and_strikethrough():
    assert clean("<mark>Fato Relevante</mark>") == "Fato Relevante"
    assert clean("ri@vale.com</u> Thursday") == "ri@vale.com Thursday"
    assert clean("caixa l ~~íquido re~~ cebido") == "caixa l íquido re cebido"


def test_clean_drops_picture_text_markers_but_keeps_the_text():
    """Real case (Itaú report): text extracted from inside a chart is wrapped in HTML
    comments. The markers are noise; the text between them is content."""
    raw = (
        "R$ 12,3 bi\n\n<!-- Start of picture text -->\n-27,0%  vs dez/24 "
        "<!-- End of picture text -->"
    )

    assert clean(raw) == "R$ 12,3 bi\n\n-27,0%  vs dez/24"


def test_clean_removes_tokens_without_meaning():
    raw = (
        "|**Lucro líquido**|**15.653**|\n\n\n\n|Corporativo<br>e outros|1|\n"
        "==> picture [10 x 10] intentionally omitted <=="
    )

    assert clean(raw) == "|Lucro líquido|15.653|\n\n|Corporativo e outros|1|"
