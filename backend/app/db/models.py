"""Database models.

Data from CVM is split in two paths:
- Numbers (structured DFP/ITR filings) -> financial_statements, queried with SQL,
  so the LLM never has to "read" a number out of a PDF.
- Text (PDF filings) -> documents -> chunks, searched by the RAG
  (semantic search on `embedding` + keyword search on `search_tsv`).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Output size of intfloat/multilingual-e5-base. Changing the model means
# changing this value and re-embedding every chunk.
EMBEDDING_DIM = 768


class DocumentStatus(StrEnum):
    """Pipeline stage a document has reached. Each worker moves it one step forward."""

    PENDING = "pending"
    DOWNLOADED = "downloaded"
    PARSED = "parsed"
    EMBEDDED = "embedded"
    FAILED = "failed"
    # Same file (same SHA-256) as another document: not stored or processed again.
    # `duplicate_of_id` points to the original, `storage_key` to the original's object.
    DUPLICATE = "duplicate"


class StatementLayout(StrEnum):
    """Chart of accounts a company files its statements with."""

    INDUSTRIAL = "industrial"  # commercial, industrial and service companies
    BANK = "bank"  # financial institutions


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


def _str_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    """Stores the enum as VARCHAR + CHECK constraint (easier to migrate than a native PG enum)."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [m.value for m in members],
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Company(TimestampMixin, Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    cvm_code: Mapped[str] = mapped_column(String(10), unique=True)
    cnpj: Mapped[str] = mapped_column(String(14), unique=True)  # digits only
    name: Mapped[str] = mapped_column(String(200))
    sector: Mapped[str | None] = mapped_column(String(200))
    tickers: Mapped[list[str]] = mapped_column(ARRAY(String(12)), server_default="{}")
    statement_layout: Mapped[StatementLayout] = mapped_column(
        _str_enum(StatementLayout, "statement_layout"),
        server_default=StatementLayout.INDUSTRIAL.value,
    )

    documents: Mapped[list["Document"]] = relationship(back_populates="company")


class Document(TimestampMixin, Base):
    """A filing downloaded from CVM (release, material fact, ITR/DFP PDF...).

    To find the documents whose content answers questions, query the
    `searchable_documents` view (migration 0004), not this table filtered by
    `is_latest`: when the latest version is a duplicate, the content lives in
    the original document, which is not flagged as latest.
    """

    __tablename__ = "documents"
    __table_args__ = (
        # Idempotency at the metadata level: the same CVM filing is registered once.
        UniqueConstraint("source", "source_id"),
        Index("ix_documents_company_id_reference_date", "company_id", "reference_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(20))  # CVM dataset: "ipe", "itr", "dfp"
    source_id: Mapped[str] = mapped_column(String(100))  # CVM's own id for the filing
    doc_type: Mapped[str] = mapped_column(String(100))  # e.g. "Press-release", "Fato Relevante"
    title: Mapped[str | None] = mapped_column(Text)
    reference_date: Mapped[date]
    # IPE's Data_Entrega: the day the filing reached CVM and became public. Not the
    # same as reference_date (an earnings release refers to the quarter's last day).
    # The event date for app/impact. Null only for rows collected before it existed.
    delivered_on: Mapped[date | None]
    # CVM lets companies re-file a corrected document; every version is kept
    # and only the latest one is used to answer questions.
    version: Mapped[int] = mapped_column(server_default="1")
    is_latest: Mapped[bool] = mapped_column(server_default=text("true"))
    source_url: Mapped[str] = mapped_column(Text)
    # SHA-256 of the file. Idempotency at the content level: identical files are stored once.
    content_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    storage_key: Mapped[str | None] = mapped_column(Text)  # object key in the S3 bucket
    # Set when status is "duplicate": the document holding the same file and its content.
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[DocumentStatus] = mapped_column(
        _str_enum(DocumentStatus, "document_status"),
        server_default=DocumentStatus.PENDING.value,
        index=True,
    )
    error: Mapped[str | None] = mapped_column(Text)
    # Set with status "failed": "download", "parse" or "embed" (retry resumes there).
    failed_stage: Mapped[str | None] = mapped_column(String(20))
    page_count: Mapped[int | None]

    company: Mapped[Company] = relationship(back_populates="documents")
    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class Chunk(Base):
    """A piece of a document's text, the unit the RAG retrieves and cites."""

    __tablename__ = "chunks"
    __table_args__ = (
        # Idempotency when a document is re-processed.
        UniqueConstraint("document_id", "chunk_index"),
        # Approximate nearest-neighbor index for semantic search (cosine distance).
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # Full-text index for keyword search ("EBITDA", "PETR4", "dívida líquida").
        Index("ix_chunks_search_tsv", "search_tsv", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    chunk_index: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    page_start: Mapped[int]
    page_end: Mapped[int]
    token_count: Mapped[int | None]
    # Filled by the embedding stage; NULL until then.
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    # Generated by Postgres from `content`; never written by the app.
    search_tsv: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("to_tsvector('portuguese', content)", persisted=True)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[Document] = relationship(back_populates="chunks")


class FinancialStatement(Base):
    """One account line of a structured DFP/ITR statement (long format: one row per account).

    Key metrics (revenue, net income, net debt...) will be exposed as SQL views on top of
    this table once real CVM data is loaded, since account codes differ between
    industrial companies and banks.
    """

    __tablename__ = "financial_statements"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "report_type",
            "statement",
            "consolidated",
            "reference_date",
            "version",
            "account_code",
            "period_start",
            "period_end",
            name="uq_financial_statements_row",
            # period_start is NULL for balance sheet lines; NULLs must still collide.
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_financial_statements_lookup", "company_id", "account_code", "period_end"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    report_type: Mapped[str] = mapped_column(String(3))  # "DFP" (annual) or "ITR" (quarterly)
    # CVM statement code: BPA, BPP, DRE, DRA, DFC_MD, DFC_MI, DVA, DMPL
    statement: Mapped[str] = mapped_column(String(10))
    consolidated: Mapped[bool]
    reference_date: Mapped[date]
    version: Mapped[int] = mapped_column(server_default="1")
    is_latest: Mapped[bool] = mapped_column(server_default=text("true"))
    period_start: Mapped[date | None]  # NULL for balance sheet (a point in time)
    period_end: Mapped[date]
    account_code: Mapped[str] = mapped_column(String(30))  # e.g. "3.01" (revenue)
    account_name: Mapped[str] = mapped_column(Text)
    # Always in currency units: CVM reports some companies in thousands, scaled on load.
    value: Mapped[Decimal] = mapped_column(Numeric(24, 2))
    currency: Mapped[str] = mapped_column(String(3), server_default="BRL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IngestionJob(Base):
    """Tracks every job sent to the queue, so GET /jobs/{id} can report its progress."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    job_type: Mapped[str] = mapped_column(String(50), index=True)
    status: Mapped[JobStatus] = mapped_column(
        _str_enum(JobStatus, "job_status"), server_default=JobStatus.QUEUED.value, index=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    attempts: Mapped[int] = mapped_column(server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Metric(Base):
    """Catalog of financial metrics: what can be asked and what each one means.

    Values come from the `company_metrics` view (migration 0005), which reads
    financial_statements through `account_mappings`.
    """

    __tablename__ = "metrics"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)  # e.g. "lucro_liquido"
    description: Mapped[str] = mapped_column(Text)
    # "flow" covers a period (income statement); "stock" is a point in time (balance sheet).
    kind: Mapped[str] = mapped_column(String(10))


class AccountMapping(Base):
    """Which accounts make up a metric, per chart of accounts.

    A metric is the sum of `sign * value` of its accounts, so it can combine
    several (e.g. net debt = loans - cash). All accounts of a metric must be of
    the same kind (all flows or all stocks).
    """

    __tablename__ = "account_mappings"

    metric: Mapped[str] = mapped_column(
        ForeignKey("metrics.name", ondelete="CASCADE"), primary_key=True
    )
    layout: Mapped[StatementLayout] = mapped_column(
        _str_enum(StatementLayout, "account_mapping_layout"), primary_key=True
    )
    statement: Mapped[str] = mapped_column(String(10), primary_key=True)  # e.g. "DRE", "BPP"
    account_code: Mapped[str] = mapped_column(String(30), primary_key=True)
    sign: Mapped[int] = mapped_column(SmallInteger, server_default="1")


class LlmCall(Base):
    """One row per LLM call: the quota guard counts them (see app/llm/quota.py)."""

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    model: Mapped[str] = mapped_column(String(100))
    purpose: Mapped[str] = mapped_column(String(30))  # e.g. "ask"
    status: Mapped[str] = mapped_column(String(20), server_default="started")  # ok / error
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]


class ClientRequest(Base):
    """One row per question a client asked: the per-client daily limit counts them
    (see app/api/limits.py). Rows are kept for two days only: an IP address is
    personal data, and older rows are useless to the limit."""

    __tablename__ = "client_requests"
    __table_args__ = (Index("ix_client_requests_client_created_at", "client", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    client: Mapped[str] = mapped_column(String(50))  # IPv4, or the IPv6 /64
    route: Mapped[str] = mapped_column(String(30))  # e.g. "/agent/stream"
    # Which allowance the request counts against: "llm" (questions) or "forum"
    # (posts). Each has its own daily limit, so posting doesn't use up questions.
    bucket: Mapped[str] = mapped_column(String(10), server_default="llm")


class MarketCache(Base):
    """A market data response kept for the day (see app/market/cache.py)."""

    __tablename__ = "market_cache"
    __table_args__ = (UniqueConstraint("provider", "tool", "ticker", "fetched_on"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider: Mapped[str] = mapped_column(String(30))
    tool: Mapped[str] = mapped_column(String(50))
    ticker: Mapped[str] = mapped_column(String(12))
    fetched_on: Mapped[date]
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class ForumTopic(Base):
    """A question in the forum. Anonymous: a nickname, never an address or account.

    Published at once; hidden when enough people report it or the operator hides it
    (app/api/forum.py). Hidden topics stay in the table, so the operator can restore one.
    """

    __tablename__ = "forum_topics"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Bumped by each reply: the list shows the liveliest topics first.
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    nickname: Mapped[str] = mapped_column(String(30))
    ticker: Mapped[str | None] = mapped_column(String(12), index=True)  # None: "Geral"
    hidden: Mapped[bool] = mapped_column(server_default=text("false"))
    reports: Mapped[int] = mapped_column(server_default=text("0"))
    reply_count: Mapped[int] = mapped_column(server_default=text("0"))
    # The reply the operator marked as the answer. use_alter: the two tables point
    # at each other, so this key is added after both exist.
    solution_reply_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("forum_replies.id", ondelete="SET NULL", use_alter=True),
    )

    replies: Mapped[list["ForumReply"]] = relationship(
        back_populates="topic",
        order_by="ForumReply.id",
        foreign_keys="ForumReply.topic_id",
        cascade="all, delete-orphan",
    )


class ForumReply(Base):
    __tablename__ = "forum_replies"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("forum_topics.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    body: Mapped[str] = mapped_column(Text)
    nickname: Mapped[str] = mapped_column(String(30))
    # Written with the admin token: shown with the "Equipe" badge.
    is_staff: Mapped[bool] = mapped_column(server_default=text("false"))
    hidden: Mapped[bool] = mapped_column(server_default=text("false"))
    reports: Mapped[int] = mapped_column(server_default=text("0"))

    topic: Mapped[ForumTopic] = relationship(back_populates="replies", foreign_keys=[topic_id])


class ForumReport(Base):
    """One report per client per post, so one person can't hide a post alone.

    The client address is personal data and is only needed while a report can
    still matter: rows older than 30 days are deleted (app/api/forum.py).
    """

    __tablename__ = "forum_reports"
    __table_args__ = (UniqueConstraint("kind", "target_id", "client"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))  # "topic" or "reply"
    target_id: Mapped[int] = mapped_column(BigInteger)
    client: Mapped[str] = mapped_column(String(50))


class DailyPrice(Base):
    """A daily close: B3 shares from COTAHIST (app/market/cotahist.py) and macro series.

    Every round-lot share is kept (the market network ranks them by volume), plus
    BOVA11 and three macro series under codes no B3 ticker can take (B3 tickers end
    in digits): BRENT (US$/barrel, EIA), USDBRL (PTAX, Banco Central) and IRONORE
    (CNY/tonne, Dalian), see app/market/macro.py. Share prices are as traded: not
    adjusted for payouts or splits (app/impact/study.py handles both).
    """

    __tablename__ = "daily_prices"

    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    trade_date: Mapped[date] = mapped_column(primary_key=True)
    close: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    # R$ traded in the session (COTAHIST VOLTOT). Null for macro series.
    volume: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))


class CopomMeeting(Base):
    """A Copom meeting and its Selic decision, from Banco Central (app/market/copom.py).

    A macro event for app/events: the statement comes out after B3's close.
    """

    __tablename__ = "copom_meetings"

    number: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))


class GdeltDay(Base):
    """A day of news about Brazil in GDELT (app/market/gdelt.py): one row, no articles.

    app/events turns days far above the usual volume into macro events. `files`
    says how many of the day's 96 slots were read: a day is read once, and a
    partial one (a slot not published yet) is read again.
    """

    __tablename__ = "gdelt_days"

    day: Mapped[date] = mapped_column(primary_key=True)
    articles: Mapped[int]  # distinct articles about events in Brazil
    tone: Mapped[float | None]  # mean tone, about -10 (negative) to +10
    top_urls: Mapped[list[str]] = mapped_column(JSONB, default=list)
    files: Mapped[int]
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Payout(Base):
    """A cash payout per share (dividend, JCP, capital return), from dados-b3.

    Replaced as a whole per ticker on each refresh (app/workers/prices.py): the
    provider's history is the source of truth, and two rows may legitimately be
    equal (two JCP installments of the same value on the same record date).
    """

    __tablename__ = "payouts"
    __table_args__ = (Index("ix_payouts_ticker_record_date", "ticker", "record_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticker: Mapped[str] = mapped_column(String(12))
    # "Data com": the last session that trades with the right; the next one is ex.
    record_date: Mapped[date]
    kind: Mapped[str] = mapped_column(String(20))  # DIVIDENDO, JCP, RENDIMENTO, RESTITUICAO
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 8))  # R$ per share, gross
    fetched_on: Mapped[date]
