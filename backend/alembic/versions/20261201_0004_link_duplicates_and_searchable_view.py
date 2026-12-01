"""link duplicates to their original and add the searchable_documents view

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-01

Problem: when a company re-files a document with the very same file, the new
version (flagged is_latest) is a "duplicate" without content of its own, and
the original (with the content) is no longer flagged is_latest. Filtering by
is_latest alone would hide the document from search.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The one definition of "documents whose content represents the current
# version": a document with content of its own that is the latest version,
# or whose latest version is a duplicate of it.
SEARCHABLE_DOCUMENTS = """
CREATE VIEW searchable_documents AS
SELECT d.*
  FROM documents d
 WHERE d.duplicate_of_id IS NULL
   AND d.status <> 'duplicate'
   AND (
        d.is_latest
        OR EXISTS (
            SELECT 1
              FROM documents dup
             WHERE dup.duplicate_of_id = d.id
               AND dup.is_latest
        )
   )
"""


def upgrade() -> None:
    op.add_column("documents", sa.Column("duplicate_of_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_documents_duplicate_of_id_documents"),
        "documents",
        "documents",
        ["duplicate_of_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_documents_duplicate_of_id"), "documents", ["duplicate_of_id"], unique=False
    )

    # Backfill: until now the link only existed as the shared storage key.
    op.execute(
        """
        UPDATE documents dup
           SET duplicate_of_id = original.id,
               error = NULL
          FROM documents original
         WHERE dup.status = 'duplicate'
           AND original.content_hash IS NOT NULL
           AND original.storage_key = dup.storage_key
        """
    )
    op.execute(SEARCHABLE_DOCUMENTS)


def downgrade() -> None:
    op.execute("DROP VIEW searchable_documents")
    op.execute(
        """
        UPDATE documents
           SET error = 'same file as document ' || duplicate_of_id
         WHERE duplicate_of_id IS NOT NULL
        """
    )
    op.drop_index(op.f("ix_documents_duplicate_of_id"), table_name="documents")
    op.drop_constraint(
        op.f("fk_documents_duplicate_of_id_documents"), "documents", type_="foreignkey"
    )
    op.drop_column("documents", "duplicate_of_id")
