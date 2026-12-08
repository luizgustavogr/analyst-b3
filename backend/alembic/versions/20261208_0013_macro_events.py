"""macro events: Copom meetings and GDELT news volume

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-08

Sources of the macro events (app/events): the Copom's decisions and a daily
count of news about Brazil. Oil and dollar shocks come from daily_prices.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "copom_meetings",
        sa.Column("number", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
    )
    op.create_index("ix_copom_meetings_day", "copom_meetings", ["day"])
    op.create_table(
        "gdelt_days",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("articles", sa.Integer(), nullable=False),
        sa.Column("tone", sa.Float(), nullable=True),
        sa.Column("top_urls", postgresql.JSONB(), nullable=False),
        sa.Column("files", sa.Integer(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("gdelt_days")
    op.drop_index("ix_copom_meetings_day", table_name="copom_meetings")
    op.drop_table("copom_meetings")
