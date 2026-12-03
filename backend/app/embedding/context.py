"""What text goes into a chunk's vector.

A chunk alone often doesn't say whose numbers it holds: a table row
"Lucro líquido | 15.653" could be any company in any quarter. Optionally, a
short header with the company, document and date is prepended before
embedding. It is not stored in chunks.content: it is rebuilt from the
document's metadata, so it can change without re-parsing.
"""

from dataclasses import dataclass
from datetime import date

# Bumped whenever the header format changes, so stale vectors can be found.
HEADER_VERSION = "ctx1"


@dataclass(frozen=True)
class ChunkContext:
    company: str
    ticker: str | None
    doc_type: str
    title: str | None
    reference_date: date


def quarter_label(day: date) -> str:
    """Brazilian filings name periods like "2T26" (2nd quarter of 2026)."""
    return f"{(day.month - 1) // 3 + 1}T{day.year % 100:02d}"


def header(ctx: ChunkContext) -> str:
    company = f"{ctx.company} ({ctx.ticker})" if ctx.ticker else ctx.company
    parts = [company, ctx.doc_type]
    if ctx.title and ctx.title != ctx.doc_type:
        parts.append(ctx.title)
    parts.append(f"{ctx.reference_date.strftime('%d/%m/%Y')} ({quarter_label(ctx.reference_date)})")
    return " | ".join(parts)


def passage_text(content: str, ctx: ChunkContext, with_header: bool) -> str:
    return f"{header(ctx)}\n{content}" if with_header else content


def embedding_signature(model: str, onnx_file: str, with_header: bool) -> str:
    """Stored in chunks.embedding_model: how exactly the vector was produced."""
    return f"{model}/{onnx_file}/{HEADER_VERSION if with_header else 'noctx'}"
