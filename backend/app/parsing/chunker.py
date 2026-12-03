"""Structure-aware chunking: page Markdown -> chunks of at most `max_tokens`.

1. Blocks: each page is cut into paragraphs, headings and tables. A short line
   right before a table (e.g. "TABELA 20 - DRE POR SEGMENTO") becomes its title.
2. Fit: a block over the limit is split. A table is split by rows, repeating
   its title and header row in every piece, so numbers never lose their
   column labels. Text goes through LangChain's RecursiveCharacterTextSplitter
   (paragraphs, then lines, then sentences, then words).
3. Pack: consecutive blocks are grouped up to the limit, never cutting a block.
   A heading starts a new chunk once the current one is half full. Each chunk
   keeps the range of pages it came from, for citations.
4. Merge tiny chunks (orphan headings, footnotes) into a neighbor.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.parsing.pdf import Page

CountTokens = Callable[[str], int]

SEPARATOR = "\n\n"
TITLE_MAX_TOKENS = 40  # a line longer than this before a table is a paragraph, not a title
MIN_TOKENS = 40  # smaller chunks (orphan headings, footnotes) are merged into a neighbor


@dataclass(frozen=True)
class Block:
    text: str
    page: int
    kind: str  # "text", "heading" or "table"
    title: str | None = None  # tables only

    @property
    def full_text(self) -> str:
        return f"{self.title}\n{self.text}" if self.title else self.text


@dataclass(frozen=True)
class TextChunk:
    content: str
    page_start: int
    page_end: int
    token_count: int


def _is_table_line(line: str) -> bool:
    return line.lstrip().startswith("|")


def page_blocks(page: Page, count: CountTokens) -> list[Block]:
    blocks: list[Block] = []
    lines = page.markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if _is_table_line(line):
            start = i
            while i < len(lines) and _is_table_line(lines[i]):
                i += 1
            table = "\n".join(lines[start:i])
            title = None
            previous = blocks[-1] if blocks else None
            if previous and previous.kind != "table" and count(previous.text) <= TITLE_MAX_TOKENS:
                title = blocks.pop().text
            blocks.append(Block(table, page.number, "table", title))
            continue
        if not line.strip():
            i += 1
            continue
        if line.startswith("#"):
            blocks.append(Block(line.lstrip("#").strip(), page.number, "heading"))
            i += 1
            continue
        start = i
        while i < len(lines) and lines[i].strip() and not _is_table_line(lines[i]):
            if i > start and lines[i].startswith("#"):
                break
            i += 1
        blocks.append(Block("\n".join(lines[start:i]), page.number, "text"))
    return blocks


def _split_table(block: Block, max_tokens: int, count: CountTokens, split_text) -> list[Block]:
    """Rows in pieces under the limit, each piece with the title and header row."""
    lines = block.text.splitlines()
    # Markdown table: header row, separator row (|---|---|), then data rows.
    has_separator = len(lines) > 1 and set(lines[1].replace("|", "").strip()) <= set("-: ")
    header = lines[:2] if has_separator else lines[:1]
    rows = lines[len(header) :]

    def piece(chunk_rows: list[str]) -> Block:
        return replace(block, text="\n".join(header + chunk_rows))

    if count(piece([]).full_text) > max_tokens:
        # Title + header alone don't fit: this is text laid out as a table (e.g. a
        # 2-column annex), not a data table. Repeating the header can't work.
        return [Block(t, block.page, "text") for t in split_text(block.full_text)]

    pieces: list[Block] = []
    current: list[str] = []
    for row in rows:
        if count(piece([*current, row]).full_text) <= max_tokens:
            current.append(row)
            continue
        if current:
            pieces.append(piece(current))
            current = []
        if count(piece([row]).full_text) <= max_tokens:
            current = [row]
        else:  # one row alone is over the limit: last resort, cut it as text
            pieces.extend(Block(t, block.page, "text") for t in split_text(row))
    if current or not pieces:
        pieces.append(piece(current))
    return pieces


def chunk_pages(
    pages: list[Page],
    *,
    max_tokens: int,
    overlap_tokens: int,
    count: CountTokens,
    min_tokens: int = MIN_TOKENS,
) -> list[TextChunk]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_tokens,
        chunk_overlap=overlap_tokens,
        length_function=count,
        separators=["\n\n", "\n", ". ", " ", ""],
        keep_separator="end",
    )

    def split_text(text: str) -> list[str]:
        return [part.strip() for part in splitter.split_text(text) if part.strip()]

    # 1 + 2: blocks, each under the limit
    blocks: list[Block] = []
    for page in pages:
        for block in page_blocks(page, count):
            if count(block.full_text) <= max_tokens:
                blocks.append(block)
            elif block.kind == "table":
                blocks.extend(_split_table(block, max_tokens, count, split_text))
            else:
                blocks.extend(replace(block, text=t) for t in split_text(block.text))

    # 3: pack consecutive blocks
    chunks: list[TextChunk] = []
    current: list[Block] = []

    def flush() -> None:
        if current:
            content = SEPARATOR.join(b.full_text for b in current)
            chunks.append(TextChunk(content, current[0].page, current[-1].page, count(content)))
            current.clear()

    for block in blocks:
        if current and block.kind == "heading":
            used = count(SEPARATOR.join(b.full_text for b in current))
            if used >= max_tokens // 2:
                flush()
        candidate = SEPARATOR.join(b.full_text for b in [*current, block])
        if current and count(candidate) > max_tokens:
            # A heading shouldn't end a chunk: it moves on with the text it introduces,
            # unless the two together would break the limit.
            last = current[-1]
            carried = (
                current.pop()
                if len(current) > 1
                and last.kind == "heading"
                and count(SEPARATOR.join([last.full_text, block.full_text])) <= max_tokens
                else None
            )
            flush()
            if carried is not None:
                current.append(carried)
        current.append(block)
    flush()
    return _merge_tiny(chunks, max_tokens=max_tokens, min_tokens=min_tokens, count=count)


def _join(first: TextChunk, second: TextChunk, count: CountTokens) -> TextChunk:
    content = SEPARATOR.join([first.content, second.content])
    return TextChunk(content, first.page_start, second.page_end, count(content))


def _merge_tiny(
    chunks: list[TextChunk], *, max_tokens: int, min_tokens: int, count: CountTokens
) -> list[TextChunk]:
    """4: a chunk under `min_tokens` (an orphan heading, a footnote, a signature) is
    merged into the next chunk (a heading introduces what follows) or, failing that,
    the previous one (a footnote belongs to what came before), if the result fits."""
    merged: list[TextChunk] = []

    def attach_to_previous_or_keep(tiny: TextChunk) -> None:
        if merged and (joined := _join(merged[-1], tiny, count)).token_count <= max_tokens:
            merged[-1] = joined
        else:
            merged.append(tiny)

    pending: TextChunk | None = None  # a tiny chunk waiting to be prepended to the next
    for chunk in chunks:
        if pending is not None:
            joined = _join(pending, chunk, count)
            if joined.token_count <= max_tokens:
                chunk = joined
            else:
                attach_to_previous_or_keep(pending)
            pending = None
        if chunk.token_count < min_tokens:
            pending = chunk
            continue
        merged.append(chunk)
    if pending is not None:
        attach_to_previous_or_keep(pending)
    return merged
