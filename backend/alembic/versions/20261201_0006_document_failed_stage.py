"""record which pipeline stage a failed document failed in

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-01

With two stages, the failed stage could be inferred (no stored file = failed
downloading). With a third one (embedding) that breaks: a re-parse that fails
keeps the old page_count and would look like an embedding failure. The stage
is now recorded explicitly.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("failed_stage", sa.String(length=20), nullable=True))
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT ck_documents_failed_stage "
        "CHECK (failed_stage IN ('download', 'parse', 'embed'))"
    )
    # Backfill with the rule used until now.
    op.execute(
        """
        UPDATE documents
           SET failed_stage = CASE WHEN storage_key IS NULL THEN 'download' ELSE 'parse' END
         WHERE status = 'failed'
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP CONSTRAINT ck_documents_failed_stage")
    op.drop_column("documents", "failed_stage")
