"""event impact: filing delivery date, daily prices and payouts

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-07

What app/impact needs to measure how the price reacted to a filing: the day the
filing became public (documents.delivered_on, filled by the next IPE collection),
closing prices from B3's COTAHIST files and cash payouts to adjust returns.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("delivered_on", sa.Date(), nullable=True))

    op.create_table(
        "daily_prices",
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("close", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.PrimaryKeyConstraint("ticker", "trade_date", name=op.f("pk_daily_prices")),
    )

    op.create_table(
        "payouts",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("record_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column("fetched_on", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payouts")),
    )
    op.create_index("ix_payouts_ticker_record_date", "payouts", ["ticker", "record_date"])


def downgrade() -> None:
    op.drop_index("ix_payouts_ticker_record_date", table_name="payouts")
    op.drop_table("payouts")
    op.drop_table("daily_prices")
    op.drop_column("documents", "delivered_on")
