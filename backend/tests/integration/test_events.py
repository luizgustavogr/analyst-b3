"""Macro events on a real Postgres: the sources' sync, GET /events, evento_macro."""

import re
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CopomMeeting, DailyPrice, GdeltDay
from app.eval import live
from app.eval.dataset import LiveLabel
from app.events import service
from app.main import app
from app.market import gdelt, macro
from app.network import service as network_service
from app.workers.events import gdelt_days_to_read, sync_copom, sync_gdelt
from app.workers.prices import sync_ore
from tests.integration.test_network import add_market
from tests.test_events import export_zip, row
from tests.test_impact_study import sessions

client = TestClient(app)
SHOCK = 200  # session of the oil shock in the synthetic market


@pytest.fixture(autouse=True)
def fresh_caches():
    service._cache.clear()
    network_service._cache.clear()
    yield
    service._cache.clear()
    network_service._cache.clear()


def fake(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_sync_copom_upserts_meetings(db: Session):
    payload = {
        "conteudo": [
            {
                "nro_reuniao": 282,
                "dataReferencia": "2026-11-04",
                "titulo": "282ª reunião - Copom mantém a taxa Selic em 13,75% a.a.",
            }
        ]
    }
    http = fake(lambda request: httpx.Response(200, json=payload))
    assert sync_copom(db, http) == 1
    assert sync_copom(db, http) == 1  # again: updated, not duplicated
    (m,) = db.scalars(select(CopomMeeting)).all()
    assert (m.number, m.day, m.title) == (
        282,
        date(2026, 11, 4),
        "Copom mantém a taxa Selic em 13,75% a.a.",
    )


def test_sync_gdelt_reads_missing_days_newest_first_and_skips_missing_slots(db: Session):
    today = date(2026, 12, 8)
    db.add(GdeltDay(day=date(2026, 12, 6), articles=10, tone=0.0, top_urls=[], files=96))
    db.commit()
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if str(request.url).endswith("000000.export.CSV.zip"):  # only midnight published
            return httpx.Response(200, content=export_zip([row("BR", f"{request.url}#a", 3)]))
        return httpx.Response(404)

    assert sync_gdelt(db, fake(handler), today, max_days=2) == 2
    days = {g.day: g for g in db.scalars(select(GdeltDay)).all()}
    # Yesterday and the day before the one already read; never today.
    assert set(days) == {date(2026, 12, 7), date(2026, 12, 6), date(2026, 12, 5)}
    assert days[date(2026, 12, 7)].files == 1 and days[date(2026, 12, 7)].articles == 1
    assert len(requested) == 2 * gdelt.SLOTS_PER_DAY
    # A recent partial day is read again; an old complete one is not.
    pending = gdelt_days_to_read(db, today)
    assert pending[0] == date(2026, 12, 7) and date(2026, 12, 6) not in pending


def add_events_market(db: Session) -> list[date]:
    days = sessions(260)
    add_market(db, days, oil_shock_at=SHOCK)
    db.add(CopomMeeting(number=290, day=days[180], title="Copom mantém a taxa Selic"))
    db.commit()
    return days


def test_events_list_copom_and_the_oil_shock_with_each_assets_reaction(db: Session):
    days = add_events_market(db)

    body = client.get("/events").json()

    by_kind = {e["kind"]: e for e in body["events"]}
    copom = by_kind["copom"]
    assert copom["id"] == "copom-290"
    assert copom["effective_on"] == str(days[180] + timedelta(days=1))
    oil = by_kind["oil"]
    assert oil["day"] == str(days[SHOCK]) and oil["size"] < -0.1
    reaction = {r["code"]: r for r in oil["reactions"]}
    assert reaction["PRIO3"]["significant"] and reaction["PRIO3"]["car"] < -0.08
    assert not reaction["ITUB4"]["significant"]  # banks follow the index, not oil
    assert body["news_days"] == 0
    assert [e["effective_on"] for e in body["events"]] == sorted(
        (e["effective_on"] for e in body["events"]), reverse=True
    )


def test_sync_ore_keeps_the_years_needed_up_to_today(db: Session):
    rows = [
        {"d": "2013-10-18", "c": "977.000"},
        {"d": "2026-12-07", "c": "649.000"},
        {"d": "2026-12-08", "c": "643.000"},
    ]
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json=rows)

    assert sync_ore(db, fake(handler), date(2026, 12, 7)) == 1
    assert seen == [macro.ORE_URL]
    (p,) = db.scalars(select(DailyPrice).where(DailyPrice.ticker == macro.IRON_ORE)).all()
    assert (p.trade_date, float(p.close), p.volume) == (date(2026, 12, 7), 649.0, None)


def test_an_iron_ore_shock_hits_vale_and_not_the_banks(db: Session):
    days = sessions(260)
    add_market(db, days, ore_shock_at=SHOCK)

    body = client.get("/events").json()

    ore = next(e for e in body["events"] if e["id"] == f"ore-{days[SHOCK]}")
    assert ore["kind"] == "ore" and ore["title"].startswith("Minério de ferro")
    reaction = {r["code"]: r for r in ore["reactions"]}
    assert reaction["VALE3"]["significant"] and reaction["VALE3"]["car"] < -0.08
    assert not reaction["ITUB4"]["significant"]


def test_events_need_a_year_of_prices(db: Session):
    assert client.get("/events").status_code == 404


def test_agent_tool_tells_how_an_asset_reacted_to_the_oil_shock(db: Session, monkeypatch):
    from tests.integration.test_agent import ai, ask, call, use

    add_events_market(db)
    use(
        monkeypatch,
        [
            ai(call("evento_macro", tipo="petróleo", ativo="PRIO3")),
            ai(call("responder", encontrou=True, resposta="Caiu [E1].", ids=["E1"])),
        ],
    )

    body = ask("Como a PRIO3 reagiu ao choque do petróleo?")

    result = body["tool_calls"][0]["result"]
    assert result.startswith("[E1] choque do petróleo | Petróleo Brent −")
    assert "PRIO3 CAR −" in result and "significativo" in result
    assert re.search(r"\(z [+-]\d+,\d\d, ", result)  # Brazilian decimal comma, as the CAR
    (cited,) = body["citations"]
    assert cited["kind"] == "macro" and cited["data"]["reaction"]["significant"]
    assert any("Eventos macro" in d for d in body["disclaimers"])


def test_live_eval_labels_read_the_same_tables_as_the_tools(db: Session):
    days = add_events_market(db)
    body = client.get("/events").json()
    oil = next(e for e in body["events"] if e["kind"] == "oil")
    prio = next(r for r in oil["reactions"] if r["code"] == "PRIO3")

    def tokens(**kw):
        return live.resolve(db, LiveLabel(**kw))

    assert tokens(kind="macro_car", a="PRIO3", event=oil["id"]) == [
        f"{abs(prio['car']) * 100:.1f}".replace(".", ",")
    ]
    assert tokens(kind="macro_car", a="ITUB4", event="latest:copom") is not None
    assert tokens(kind="macro_car", a="ITUB4", event="oil-1999-01-01") is None
    (rho,) = tokens(kind="rho", a="PETR4", b="BRENT")
    assert rho.startswith("0,")
    path = tokens(kind="path", a="BRENT", b="ITUB4")
    assert path[-1].startswith("0,") and len(path) >= 2
    assert str(days[SHOCK]) in oil["id"]
