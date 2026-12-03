"""Operations command: parse already parsed documents again.

Needed whenever chunking changes (chunker code, chunk size), so the whole
corpus matches the current rules.

    python -m app.workers.reparse --dry-run            # what would be re-parsed
    python -m app.workers.reparse                      # every parsed document
    python -m app.workers.reparse --doc-type Press-release
    python -m app.workers.reparse --document 82

Documents go back to `downloaded` and are queued. Their old chunks stay in
place until each one is parsed again (the parse replaces them in a single
transaction), so search keeps working meanwhile.
"""

import argparse
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentStatus
from app.db.session import SessionLocal
from app.workers.parse import enqueue_parse


def find_parsed(db: Session, doc_type: str | None = None, document_id: int | None = None):
    # Embedded documents too: re-parsing replaces their chunks, so they get re-embedded.
    query = select(Document).where(
        Document.status.in_([DocumentStatus.PARSED, DocumentStatus.EMBEDDED])
    )
    if doc_type is not None:
        query = query.where(Document.doc_type == doc_type)
    if document_id is not None:
        query = query.where(Document.id == document_id)
    return db.scalars(query.order_by(Document.id)).all()


def reparse(db: Session, doc_type: str | None = None, document_id: int | None = None) -> list[int]:
    docs = find_parsed(db, doc_type, document_id)
    for doc in docs:
        doc.status = DocumentStatus.DOWNLOADED
    db.commit()  # before publishing, so the parse task finds them ready
    for doc in docs:
        enqueue_parse(doc.id)
    return [doc.id for doc in docs]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.workers.reparse", description=__doc__)
    parser.add_argument("--doc-type", help='e.g. "Press-release"')
    parser.add_argument("--document", type=int, help="a single document id")
    parser.add_argument("--dry-run", action="store_true", help="only list, change nothing")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        if args.dry_run:
            docs = find_parsed(db, args.doc_type, args.document)
            pages = sum(d.page_count or 0 for d in docs)
            print(f"would re-parse {len(docs)} document(s), {pages} page(s)")
            return 0
        ids = reparse(db, args.doc_type, args.document)
    print(f"queued {len(ids)} document(s) for parsing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
