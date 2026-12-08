"""market network: traded volume and more precision in daily_prices

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-08

The market network (app/network) ranks shares by traded volume, and its macro
series need more than two decimals (the dollar's PTAX has four).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("daily_prices", sa.Column("volume", sa.Numeric(precision=20, scale=2)))
    op.alter_column(
        "daily_prices",
        "close",
        type_=sa.Numeric(precision=14, scale=4),
        existing_type=sa.Numeric(precision=14, scale=2),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "daily_prices",
        "close",
        type_=sa.Numeric(precision=14, scale=2),
        existing_type=sa.Numeric(precision=14, scale=4),
        existing_nullable=False,
    )
    op.drop_column("daily_prices", "volume")
