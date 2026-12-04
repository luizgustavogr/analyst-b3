"""Fórum de dúvidas: anonymous topics and replies, moderated after the fact.

Anyone posts with a nickname, no account. That makes it the one place where a
visitor publishes text other visitors read, so:

- Text is stored and returned as plain text. The page renders it as text (React
  escapes it), never as HTML or Markdown, and links are not made clickable: a post
  can't run a script or dress up a phishing link.
- Each client (IP; IPv6 /64) gets a daily allowance of posts of its own
  (app/api/limits.py, bucket "forum"), apart from the questions' allowance.
- Nicknames that would pose as the team ("Equipe", "Admin", ...) are refused.
  Replies written with the admin token carry is_staff instead, shown as a badge
  the page draws: the badge can't be typed into a nickname.
- A post that enough distinct clients report is hidden until the operator looks
  at it; the operator hides, restores and marks the solution with the admin token.
- No address is stored with a post. Reports keep the client for 30 days, only so
  the same person can't report the same post twice.
"""

import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.limits import limit_forum_post, request_client
from app.api.security import IsAdmin, require_admin
from app.core.config import get_settings
from app.db.models import ForumReply, ForumReport, ForumTopic
from app.db.session import get_db
from app.market.service import SCOPED_TICKERS

router = APIRouter(prefix="/forum", tags=["forum"])

DbSession = Annotated[Session, Depends(get_db)]

REPORT_RETENTION = timedelta(days=30)

# Lowercase, no accents. Matched as a part of the nickname: "EquipeB3" is refused too.
RESERVED = (
    "equipe",
    "admin",
    "moderador",
    "moderacao",
    "suporte",
    "oficial",
    "analistab3",
    "staff",
)
NICKNAME = re.compile(r"^[\w .\-]+$")  # \w includes accented letters
# Control characters (but not newline or tab) and invisible ones that can disguise text.
INVISIBLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩﻿]")


def clean_text(value: str) -> str:
    """Trimmed, without invisible characters, at most one blank line in a row."""
    value = INVISIBLE.sub("", unicodedata.normalize("NFC", value)).replace("\r\n", "\n")
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _folded(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", plain.lower())


class _Post(BaseModel):
    nickname: str = Field(min_length=2, max_length=30)
    body: str = Field(min_length=2, max_length=4000)

    @field_validator("body")
    @classmethod
    def _body(cls, value: str) -> str:
        value = clean_text(value)
        if len(value) < 2:
            raise ValueError("texto vazio")
        return value

    @field_validator("nickname")
    @classmethod
    def _nickname(cls, value: str) -> str:
        value = " ".join(clean_text(value).split())
        if len(value) < 2 or not NICKNAME.match(value):
            raise ValueError("apelido: letras, números, espaço, ponto, hífen ou sublinhado")
        folded = _folded(value)
        if any(word in folded for word in RESERVED):
            raise ValueError("apelido reservado à equipe")
        return value


class TopicIn(_Post):
    title: str = Field(min_length=5, max_length=120)
    ticker: str | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        value = " ".join(clean_text(value).split())
        if len(value) < 5:
            raise ValueError("título curto demais")
        return value

    @field_validator("ticker")
    @classmethod
    def _ticker(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        value = value.upper()
        if value not in SCOPED_TICKERS:
            raise ValueError("empresa fora da cobertura")
        return value


class ReplyIn(_Post):
    pass


class ReplyOut(BaseModel):
    id: int
    created_at: datetime
    nickname: str | None  # None when hidden (public view)
    body: str | None
    is_staff: bool
    hidden: bool

    @classmethod
    def of(cls, r: ForumReply, admin: bool) -> "ReplyOut":
        shown = admin or not r.hidden
        return cls(
            id=r.id,
            created_at=r.created_at,
            nickname=r.nickname if shown else None,
            body=r.body if shown else None,
            is_staff=r.is_staff,
            hidden=r.hidden,
        )


class TopicSummary(BaseModel):
    id: int
    created_at: datetime
    last_activity_at: datetime
    title: str
    nickname: str
    ticker: str | None
    reply_count: int
    solved: bool
    hidden: bool  # only ever true for the operator


class TopicOut(TopicSummary):
    body: str
    solution_reply_id: int | None
    replies: list[ReplyOut]


class TopicPage(BaseModel):
    topics: list[TopicSummary]
    total: int


def _summary(t: ForumTopic) -> TopicSummary:
    return TopicSummary(
        id=t.id,
        created_at=t.created_at,
        last_activity_at=t.last_activity_at,
        title=t.title,
        nickname=t.nickname,
        ticker=t.ticker,
        reply_count=t.reply_count,
        solved=t.solution_reply_id is not None,
        hidden=t.hidden,
    )


def _topic(db: Session, topic_id: int, admin: bool) -> ForumTopic:
    topic = db.get(ForumTopic, topic_id)
    # A hidden topic doesn't exist for the public: 404, not "hidden", so the
    # reason a post was removed doesn't advertise itself.
    if topic is None or (topic.hidden and not admin):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tópico não encontrado")
    return topic


def _detail(topic: ForumTopic, admin: bool) -> TopicOut:
    return TopicOut(
        **_summary(topic).model_dump(),
        body=topic.body,
        solution_reply_id=topic.solution_reply_id,
        replies=[ReplyOut.of(r, admin) for r in topic.replies],
    )


@router.get("/topics")
def list_topics(
    db: DbSession,
    admin: IsAdmin,
    ticker: str | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> TopicPage:
    """Newest activity first. ?ticker=GERAL lists the topics with no company."""
    query = select(ForumTopic)
    if not admin:
        query = query.where(ForumTopic.hidden.is_(False))
    if ticker:
        ticker = ticker.upper()
        query = query.where(
            ForumTopic.ticker.is_(None) if ticker == "GERAL" else ForumTopic.ticker == ticker
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(ForumTopic.last_activity_at.desc(), ForumTopic.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return TopicPage(topics=[_summary(t) for t in rows], total=total)


@router.post("/topics", status_code=status.HTTP_201_CREATED)
def create_topic(body: TopicIn, request: Request, db: DbSession, admin: IsAdmin) -> TopicOut:
    if not admin:
        limit_forum_post(request, db)
    topic = ForumTopic(title=body.title, body=body.body, nickname=body.nickname, ticker=body.ticker)
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return _detail(topic, admin)


@router.get("/topics/{topic_id}")
def get_topic(topic_id: int, db: DbSession, admin: IsAdmin) -> TopicOut:
    return _detail(_topic(db, topic_id, admin), admin)


@router.post("/topics/{topic_id}/replies", status_code=status.HTTP_201_CREATED)
def create_reply(
    topic_id: int, body: ReplyIn, request: Request, db: DbSession, admin: IsAdmin
) -> ReplyOut:
    topic = _topic(db, topic_id, admin)
    if not admin:
        limit_forum_post(request, db)
    reply = ForumReply(topic_id=topic.id, body=body.body, nickname=body.nickname, is_staff=admin)
    db.add(reply)
    # In SQL, not in Python: two replies at once both count.
    db.execute(
        update(ForumTopic)
        .where(ForumTopic.id == topic.id)
        .values(reply_count=ForumTopic.reply_count + 1, last_activity_at=func.now())
    )
    db.commit()
    db.refresh(reply)
    return ReplyOut.of(reply, admin)


class ReportResult(BaseModel):
    hidden: bool


def _report(
    db: Session, request: Request, kind: Literal["topic", "reply"], target: ForumTopic | ForumReply
) -> ReportResult:
    now = datetime.now(UTC)
    db.execute(delete(ForumReport).where(ForumReport.created_at < now - REPORT_RETENTION))
    # ON CONFLICT DO NOTHING: a second report from the same client counts once.
    inserted = db.execute(
        insert(ForumReport)
        .values(kind=kind, target_id=target.id, client=request_client(request))
        .on_conflict_do_nothing()
        .returning(ForumReport.id)
    ).first()
    if inserted:
        target.reports += 1
        if target.reports >= get_settings().forum_report_threshold:
            target.hidden = True
    db.commit()
    return ReportResult(hidden=target.hidden)


@router.post("/topics/{topic_id}/report")
def report_topic(topic_id: int, request: Request, db: DbSession) -> ReportResult:
    topic = _topic(db, topic_id, admin=False)
    return _report(db, request, "topic", topic)


@router.post("/replies/{reply_id}/report")
def report_reply(reply_id: int, request: Request, db: DbSession) -> ReportResult:
    reply = db.get(ForumReply, reply_id)
    if reply is None or reply.hidden:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "resposta não encontrada")
    return _report(db, request, "reply", reply)


class Visibility(BaseModel):
    hidden: bool


@router.patch("/topics/{topic_id}", dependencies=[Depends(require_admin)])
def moderate_topic(topic_id: int, body: Visibility, db: DbSession) -> TopicOut:
    topic = _topic(db, topic_id, admin=True)
    topic.hidden = body.hidden
    if not body.hidden:
        topic.reports = 0  # restored after review: earlier reports don't hide it again
    db.commit()
    return _detail(topic, admin=True)


@router.patch("/replies/{reply_id}", dependencies=[Depends(require_admin)])
def moderate_reply(reply_id: int, body: Visibility, db: DbSession) -> ReplyOut:
    reply = db.get(ForumReply, reply_id)
    if reply is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "resposta não encontrada")
    reply.hidden = body.hidden
    if not body.hidden:
        reply.reports = 0
    db.commit()
    return ReplyOut.of(reply, admin=True)


class Solution(BaseModel):
    reply_id: int | None


@router.put("/topics/{topic_id}/solution", dependencies=[Depends(require_admin)])
def mark_solution(topic_id: int, body: Solution, db: DbSession) -> TopicOut:
    topic = _topic(db, topic_id, admin=True)
    if body.reply_id is not None and not any(r.id == body.reply_id for r in topic.replies):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "a resposta não é deste tópico")
    topic.solution_reply_id = body.reply_id
    db.commit()
    return _detail(topic, admin=True)
