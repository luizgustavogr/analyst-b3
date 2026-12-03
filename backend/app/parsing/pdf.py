"""Text extraction: each PDF page becomes Markdown, with tables as Markdown tables.

pymupdf4llm keeps a table's header, rows and columns together, so a number
never loses the column it belongs to (plain text extraction puts one number
per line). Tested on a real Petrobras release before choosing it.
"""

import re
from dataclasses import dataclass

import pymupdf
import pymupdf4llm


@dataclass(frozen=True)
class Page:
    number: int  # 1-based, as people cite pages
    markdown: str


_BOLD = re.compile(r"\*\*(.*?)\*\*")
_PICTURE = re.compile(
    r"^.*(picture|image) .*intentionally omitted.*$", re.IGNORECASE | re.MULTILINE
)
_BLANK_LINES = re.compile(r"\n{3,}")
# A footnote marker: 1-2 digits, maybe in parentheses ("EBITDA<sup>12</sup>").
_FOOTNOTE = re.compile(r"\s*<sup>\s*\(?(\d{1,2})\)?\s*</sup>")
# HTML comments are never content; pymupdf4llm uses them to mark text found inside
# pictures ("<!-- Start of picture text -->"), and that text itself is kept.
_HTML_COMMENT = re.compile(r"<!--.*?-->[ \t]*", re.DOTALL)  # line breaks around it stay
# Formatting tags the extractor emits; their content is kept.
_FORMAT_TAGS = re.compile(r"</?(?:sup|sub|mark|u|i|b|em|strong|span)\b[^>]*>", re.IGNORECASE)


def clean(markdown: str) -> str:
    """Removes what costs tokens without carrying meaning."""
    text = _BOLD.sub(r"\1", markdown)  # bold markers: ~4 tokens each, no meaning for search
    text = text.replace("<br>", " ")  # line breaks inside table cells
    text = _HTML_COMMENT.sub("", text)
    # Footnote markers stay, but apart: "EBITDA12" or "1.2342" would corrupt words
    # and numbers. Any other superscript is a real value ("4.009") or an ordinal
    # ("20th"), so only the tag goes.
    text = _FOOTNOTE.sub(r" (\1)", text)
    text = _FORMAT_TAGS.sub("", text)
    text = text.replace("~~", "")  # strikethrough artifacts; the text inside is real
    text = _PICTURE.sub("", text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return _BLANK_LINES.sub("\n\n", text).strip()


def extract_pages(pdf: bytes) -> list[Page]:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        pages = pymupdf4llm.to_markdown(
            doc,
            page_chunks=True,
            # No OCR: only 1 of 231 searchable documents is image-only (and it is a
            # presentation, which isn't parsed).
            use_ocr=False,
            # Repeated page headers/footers ("Release 1T26 | page 5") would show up
            # in every chunk as noise.
            header=False,
            footer=False,
            show_progress=False,
        )
    return [Page(number=i + 1, markdown=clean(p["text"])) for i, p in enumerate(pages)]
