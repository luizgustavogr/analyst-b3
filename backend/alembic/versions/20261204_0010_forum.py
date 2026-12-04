"""forum: topics, replies, reports; a bucket per allowance in client_requests

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-04

The "Fórum de dúvidas": anonymous topics and replies (a nickname, no account),
published at once and hidden by reports or by the operator. client_requests gets
a bucket, so forum posts count against their own daily limit, not the questions'.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "client_requests",
        sa.Column("bucket", sa.String(length=10), server_default="llm", nullable=False),
    )

    op.create_table(
        "forum_topics",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("nickname", sa.String(length=30), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=True),
        sa.Column("hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reports", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("reply_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("solution_reply_id", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forum_topics")),
    )
    op.create_index(op.f("ix_forum_topics_last_activity_at"), "forum_topics", ["last_activity_at"])
    op.create_index(op.f("ix_forum_topics_ticker"), "forum_topics", ["ticker"])

    op.create_table(
        "forum_replies",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("topic_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("nickname", sa.String(length=30), nullable=False),
        sa.Column("is_staff", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reports", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["forum_topics.id"],
            name=op.f("fk_forum_replies_topic_id_forum_topics"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forum_replies")),
    )
    op.create_index(op.f("ix_forum_replies_topic_id"), "forum_replies", ["topic_id"])

    # The topics <-> replies cycle: this key can only exist once both tables do.
    op.create_foreign_key(
        op.f("fk_forum_topics_solution_reply_id_forum_replies"),
        "forum_topics",
        "forum_replies",
        ["solution_reply_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "forum_reports",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("client", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forum_reports")),
        sa.UniqueConstraint(
            "kind", "target_id", "client", name=op.f("uq_forum_reports_kind_target_id_client")
        ),
    )
    op.create_index(op.f("ix_forum_reports_created_at"), "forum_reports", ["created_at"])


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_forum_topics_solution_reply_id_forum_replies"), "forum_topics", type_="foreignkey"
    )
    op.drop_table("forum_reports")
    op.drop_table("forum_replies")
    op.drop_table("forum_topics")
    op.drop_column("client_requests", "bucket")
