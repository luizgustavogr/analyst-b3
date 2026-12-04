"""Fórum de dúvidas (app/api/forum.py): anonymous posts, limits, reports, moderation."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import limits
from app.core.config import get_settings
from app.main import app
from tests.conftest import ADMIN_HEADERS

client = TestClient(app)

TOPIC = {"title": "Como ler o 4T calculado?", "body": "Vi a marca calculado.", "nickname": "ana"}


def new_topic(**changes: object) -> dict:
    r = client.post("/forum/topics", json={**TOPIC, **changes})
    assert r.status_code == 201, r.text
    return r.json()


def reply(topic_id: int, body: str = "É DFP menos ITR.", nickname: str = "bruno", **kw) -> dict:
    r = client.post(
        f"/forum/topics/{topic_id}/replies", json={"body": body, "nickname": nickname}, **kw
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_topic_with_replies_and_latest_activity_first(db: Session) -> None:
    old = new_topic(title="Primeiro tópico")
    new = new_topic(title="Segundo tópico", ticker="petr4")
    assert new["ticker"] == "PETR4"
    reply(old["id"])  # a reply bumps the old topic to the top

    page = client.get("/forum/topics").json()
    assert page["total"] == 2
    assert [t["id"] for t in page["topics"]] == [old["id"], new["id"]]
    assert page["topics"][0]["reply_count"] == 1

    assert client.get("/forum/topics?ticker=PETR4").json()["total"] == 1
    assert client.get("/forum/topics?ticker=GERAL").json()["total"] == 1

    detail = client.get(f"/forum/topics/{old['id']}").json()
    assert detail["body"] == TOPIC["body"]
    assert [r["nickname"] for r in detail["replies"]] == ["bruno"]
    assert detail["replies"][0]["is_staff"] is False


@pytest.mark.parametrize(
    "nickname",
    ["Equipe", "equipe B3", "Admin", "Moderação", "ADMIN_2", "Suporte oficial", "<b>x</b>"],
)
def test_nicknames_that_pose_as_the_team_or_carry_markup_are_refused(
    db: Session, nickname: str
) -> None:
    r = client.post("/forum/topics", json={**TOPIC, "nickname": nickname})
    assert r.status_code == 422


def test_text_is_kept_as_plain_text_without_invisible_characters(db: Session) -> None:
    body = "<script>alert(1)</script>‮abc​\r\n\n\n\nfim"
    topic = new_topic(body=body)
    # Kept as typed (the page escapes it), minus the invisible ones; blank lines squeezed.
    assert topic["body"] == "<script>alert(1)</script>abc\n\nfim"


def test_company_must_be_covered(db: Session) -> None:
    assert client.post("/forum/topics", json={**TOPIC, "ticker": "MGLU3"}).status_code == 422


def test_staff_reply_needs_the_token_and_marks_the_solution(db: Session) -> None:
    topic = new_topic()
    staff = reply(topic["id"], nickname="Luiz", headers=ADMIN_HEADERS)
    assert staff["is_staff"] is True

    # Without the token: no solution, no matter what the request says.
    put = f"/forum/topics/{topic['id']}/solution"
    assert client.put(put, json={"reply_id": staff["id"]}).status_code == 401
    r = client.put(put, json={"reply_id": staff["id"]}, headers=ADMIN_HEADERS)
    assert r.json()["solution_reply_id"] == staff["id"]
    assert client.get("/forum/topics").json()["topics"][0]["solved"] is True

    # A reply from another topic can't be the solution.
    other = reply(new_topic()["id"])
    assert client.put(put, json={"reply_id": other["id"]}, headers=ADMIN_HEADERS).status_code == 422


def test_reports_from_distinct_clients_hide_a_post(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    topic = new_topic()
    target = f"/forum/topics/{topic['id']}/report"

    # The same client reporting again counts once.
    for _ in range(5):
        assert client.post(target).json() == {"hidden": False}

    for address in ("198.51.100.1", "198.51.100.2"):
        monkeypatch.setattr(limits, "client_key", lambda _host, a=address: a)
        last = client.post(target).json()
    assert last == {"hidden": True}  # 3 distinct clients: the default threshold

    # Gone for the public (404, not "hidden"), still there for the operator.
    assert client.get(f"/forum/topics/{topic['id']}").status_code == 404
    assert client.get("/forum/topics").json()["total"] == 0
    admin_view = client.get("/forum/topics", headers=ADMIN_HEADERS).json()["topics"]
    assert admin_view[0]["hidden"] is True

    # Restored after review: visible again, and the old reports don't count anymore.
    patch = client.patch(
        f"/forum/topics/{topic['id']}", json={"hidden": False}, headers=ADMIN_HEADERS
    )
    assert patch.status_code == 200
    assert client.get(f"/forum/topics/{topic['id']}").status_code == 200


def test_hidden_reply_keeps_its_place_without_its_text(db: Session) -> None:
    topic = new_topic()
    bad = reply(topic["id"], body="spam spam")
    assert client.patch(f"/forum/replies/{bad['id']}", json={"hidden": True}).status_code == 401
    client.patch(f"/forum/replies/{bad['id']}", json={"hidden": True}, headers=ADMIN_HEADERS)

    public = client.get(f"/forum/topics/{topic['id']}").json()["replies"][0]
    assert public == {**public, "hidden": True, "body": None, "nickname": None}
    admin = client.get(f"/forum/topics/{topic['id']}", headers=ADMIN_HEADERS).json()
    assert admin["replies"][0]["body"] == "spam spam"


def test_posts_have_their_own_daily_allowance(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "forum_daily_limit", 2)
    monkeypatch.setattr(get_settings(), "client_daily_limit", 1)
    topic = new_topic()
    reply(topic["id"])
    r = client.post(
        f"/forum/topics/{topic['id']}/replies", json={"body": "mais", "nickname": "cris"}
    )
    assert r.status_code == 429
    assert "fórum" in r.json()["detail"]
    assert int(r.headers["Retry-After"]) > 0

    # Posting didn't use up questions: the "llm" allowance is untouched.
    limits.register(db, "testclient", "/ask")
    # And the operator is never limited.
    reply(topic["id"], nickname="Luiz", headers=ADMIN_HEADERS)
