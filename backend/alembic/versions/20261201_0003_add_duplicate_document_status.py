"""add the 'duplicate' document status

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Statuses are VARCHAR + CHECK, so adding one is just swapping the constraint.
# Raw SQL on purpose: op.drop_constraint would apply the naming convention again
# and look for "ck_documents_ck_documents_document_status".
CONSTRAINT = "ck_documents_document_status"
OLD = ("pending", "downloaded", "parsed", "embedded", "failed")
NEW = (*OLD, "duplicate")


def _check(values: tuple[str, ...]) -> str:
    return "status IN ({})".format(", ".join(f"'{v}'" for v in values))


def upgrade() -> None:
    op.execute(f"ALTER TABLE documents DROP CONSTRAINT {CONSTRAINT}")
    op.execute(f"ALTER TABLE documents ADD CONSTRAINT {CONSTRAINT} CHECK ({_check(NEW)})")


def downgrade() -> None:
    op.execute("UPDATE documents SET status = 'failed' WHERE status = 'duplicate'")
    op.execute(f"ALTER TABLE documents DROP CONSTRAINT {CONSTRAINT}")
    op.execute(f"ALTER TABLE documents ADD CONSTRAINT {CONSTRAINT} CHECK ({_check(OLD)})")
