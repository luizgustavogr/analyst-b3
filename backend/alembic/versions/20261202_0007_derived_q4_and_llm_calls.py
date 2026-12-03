"""derived 4th-quarter metrics and the LLM call log

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-02

1. CVM has no 4th-quarter ITR: the DFP reports only 12 months. For flow
   metrics (income statement), the 4th quarter is derived as 12M (DFP) minus
   9M (ITR 3rd quarter). Checked against Petrobras's own 4T25 release: net
   income attributable to shareholders 110.129 - 94.566 = 15.563 (R$ bi),
   the exact figure in the release. Derived rows are flagged (is_derived) and
   say how they were obtained, so an answer never presents them as filed.
   What CVM reports stays available alone in company_metrics_reported.

2. llm_calls: one row per Gemini call. Feeds the quota guard (the free tier
   allows 500 calls/day, 15/minute per project) and GET /usage.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COMPANY_METRICS = """
CREATE VIEW company_metrics AS
SELECT r.*, false AS is_derived
  FROM company_metrics_reported r
UNION ALL
SELECT y.company_id,
       y.ticker,
       y.metric,
       y.consolidated,
       make_date(EXTRACT(YEAR FROM y.period_end)::int, 10, 1) AS period_start,
       y.period_end,
       3 AS months,
       y.value - n.value AS value,
       greatest(y.source_reference_date, n.source_reference_date) AS source_reference_date,
       'DFP-ITR (calculado: 12M - 9M)' AS source_report_types,
       true AS is_derived
  FROM company_metrics_reported y                       -- the year (DFP)
  JOIN company_metrics_reported n                       -- January to September (ITR)
    ON n.company_id = y.company_id
   AND n.metric = y.metric
   AND n.consolidated = y.consolidated
   AND n.period_start = y.period_start
   AND n.months = 9
  JOIN metrics m ON m.name = y.metric AND m.kind = 'flow'  -- balances need no derivation
 WHERE y.months = 12
   AND EXTRACT(MONTH FROM y.period_end) = 12
   AND NOT EXISTS (                                     -- never shadow a filed quarter
        SELECT 1 FROM company_metrics_reported q
         WHERE q.company_id = y.company_id AND q.metric = y.metric
           AND q.consolidated = y.consolidated AND q.period_end = y.period_end
           AND q.months = 3)
"""


def upgrade() -> None:
    op.execute("ALTER VIEW company_metrics RENAME TO company_metrics_reported")
    op.execute(COMPANY_METRICS)

    op.create_table(
        "llm_calls",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="started", nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_calls")),
    )
    op.create_index(op.f("ix_llm_calls_created_at"), "llm_calls", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_llm_calls_created_at"), table_name="llm_calls")
    op.drop_table("llm_calls")
    op.execute("DROP VIEW company_metrics")
    op.execute("ALTER VIEW company_metrics_reported RENAME TO company_metrics")
