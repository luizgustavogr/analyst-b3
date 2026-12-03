"""market data cache (dados-b3)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03

Market data from dados-b3 is end of day: a price fetched in the morning is the
same price in the afternoon. One row per (provider, tool, ticker, day) keeps
each ticker at one query per tool per day, far below the free limit
(150 queries/day per IP without a key), and makes the agent's answers
reproducible within the day.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_cache",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("tool", sa.String(length=50), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("fetched_on", sa.Date(), nullable=False),  # São Paulo date
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_market_cache")),
        sa.UniqueConstraint(
            "provider",
            "tool",
            "ticker",
            "fetched_on",
            name=op.f("uq_market_cache_provider_tool_ticker_fetched_on"),
        ),
    )


def downgrade() -> None:
    op.drop_table("market_cache")
