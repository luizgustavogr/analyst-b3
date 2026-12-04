"""client requests (per-client daily limit)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-04

The LLM quota (llm_calls) is shared by every visitor, so one client could spend
the whole day's free quota. One row per question, by client address, lets the
API cap each client (app/api/limits.py). Rows older than two days are deleted.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "client_requests",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("client", sa.String(length=50), nullable=False),
        sa.Column("route", sa.String(length=30), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_client_requests")),
    )
    op.create_index(
        op.f("ix_client_requests_created_at"), "client_requests", ["created_at"], unique=False
    )
    op.create_index(
        "ix_client_requests_client_created_at",
        "client_requests",
        ["client", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("client_requests")
