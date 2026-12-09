"""GET /network and the agent's rede_mercado tool, on a real Postgres."""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import DailyPrice
from app.main import app
from app.network import service
from tests.test_impact_study import sessions

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_cache():
    service._cache.clear()
    yield
    service._cache.clear()


def add_market(
    db: Session,
    days: list[date],
    oil_shock_at: int | None = None,
    ore_shock_at: int | None = None,
) -> None:
    """Oil names follow Brent, Vale follows iron ore, banks follow the index; a small
    cap barely trades.
    oil_shock_at: a session where oil falls 15%, and the oil names with it;
    ore_shock_at: the same for iron ore (-12%) and Vale."""
    rng = np.random.default_rng(5)
    n = len(days)
    index, oil = rng.normal(0, 0.01, n), rng.normal(0, 0.015, n)
    if oil_shock_at is not None:
        oil[oil_shock_at] = -0.15
    series = {
        "BOVA11": index,
        "BRENT": oil,
        "USDBRL": -0.5 * index + rng.normal(0, 0.006, n),
        "PETR4": 0.8 * oil + 0.4 * index + rng.normal(0, 0.006, n),
        "PRIO3": 0.9 * oil + rng.normal(0, 0.006, n),
        "ITUB4": index + rng.normal(0, 0.004, n),
        "BBDC4": index + rng.normal(0, 0.004, n),
        "VALE3": rng.normal(0, 0.012, n),
        "TINY3": index + rng.normal(0, 0.004, n),
    }
    ore = rng.normal(0, 0.012, n)
    if ore_shock_at is not None:
        ore[ore_shock_at] = -0.12
    series["IRONORE"] = ore
    series["VALE3"] = 0.9 * ore + 0.3 * series["VALE3"]
    for code, returns in series.items():
        price = 100.0
        for i, day in enumerate(days):
            price *= float(np.exp(returns[i]))
            if code == "TINY3" and i % 3:
                continue  # trades in a third of the sessions: left out
            if code == "BRENT" and i % 50 == 7:
                continue  # U.S. holiday
            if code == "IRONORE" and 100 <= i < 105:
                continue  # Golden Week
            volume = (
                None
                if code in ("BRENT", "USDBRL", "IRONORE")
                else Decimal(10**9 if code != "TINY3" else 10)
            )
            db.add(
                DailyPrice(
                    ticker=code, trade_date=day, close=Decimal(f"{price:.4f}"), volume=volume
                )
            )
    # A second class of Petrobras, less traded: one class per company.
    for i, day in enumerate(days):
        db.add(
            DailyPrice(
                ticker="PETR3", trade_date=day, close=Decimal(30 + i % 3), volume=Decimal(10**6)
            )
        )
    db.commit()


def test_network(db: Session):
    days = sessions(260)
    add_market(db, days)

    body = client.get("/network").json()

    assert body["sessions"] == 252
    assert body["end"] == str(days[-1])
    codes = {n["code"] for n in body["nodes"]}
    assert codes == {
        "PETR4",
        "PRIO3",
        "ITUB4",
        "BBDC4",
        "VALE3",
        "BOVA11",
        "BRENT",
        "USDBRL",
        "IRONORE",
    }
    kinds = {n["code"]: n["kind"] for n in body["nodes"]}
    assert kinds["BOVA11"] == "index" and kinds["BRENT"] == "macro" and kinds["PETR4"] == "stock"
    assert len(body["edges"]) == len(codes) - 1
    covered = {n["code"] for n in body["nodes"] if n["covered"]}
    assert covered == {"PETR4", "ITUB4", "VALE3"}
    # The matrix answers "does PETR4 move more with Brent or with the index?"
    i = body["codes"].index("PETR4")
    rho = dict(zip(body["codes"], body["rho"][i], strict=True))
    assert rho["PETR4"] == 1.0
    assert rho["BRENT"] > rho["BOVA11"] > 0
    community = {n["code"]: n["community"] for n in body["nodes"]}
    assert community["PRIO3"] == community["BRENT"]
    assert community["ITUB4"] == community["BBDC4"] == community["BOVA11"]
    # Vale hangs on iron ore, despite the ore's holiday gap.
    assert {"VALE3", "IRONORE"} in [{e["a"], e["b"]} for e in body["edges"]]


def test_network_needs_a_year_of_prices(db: Session):
    assert client.get("/network").status_code == 404


def test_agent_tool_compares_an_asset_with_brent_and_the_index(db: Session, monkeypatch):
    from tests.integration.test_agent import ai, ask, call, use

    add_market(db, sessions(260))
    use(
        monkeypatch,
        [
            ai(call("rede_mercado", ativo="Petrobras", comparar_com=["PRIO3", "Magalu"])),
            ai(
                call(
                    "responder", encontrou=True, resposta="Anda mais com o Brent [R1].", ids=["R1"]
                )
            ),
        ],
    )

    body = ask("PETR4 anda mais com o Brent ou com o Ibovespa?")

    (cited,) = body["citations"]
    assert cited["kind"] == "network"
    data = cited["data"]
    assert data["code"] == "PETR4"
    rho = {c["code"]: c["rho"] for c in data["correlations"]}
    assert set(rho) == {"BOVA11", "BRENT", "USDBRL", "IRONORE", "PRIO3"}
    assert rho["BRENT"] > rho["BOVA11"]
    result = body["tool_calls"][0]["result"]
    assert result.startswith("[R1] PETR4")
    assert any("Associação, não causa" in d for d in body["disclaimers"])


def test_agent_tool_follows_the_tree_from_brent_to_a_bank(db: Session, monkeypatch):
    from tests.integration.test_agent import ai, ask, call, use

    add_market(db, sessions(260))
    use(
        monkeypatch,
        [
            ai(call("caminho_contagio", origem="petróleo", destino="Itaú")),
            ai(call("responder", encontrou=True, resposta="Passa pelo Ibovespa [R1].", ids=["R1"])),
        ],
    )

    body = ask("Como um choque no petróleo chega ao Itaú?")

    (cited,) = body["citations"]
    assert cited["kind"] == "path"
    data = cited["data"]
    assert data["path"][0] == "BRENT" and data["path"][-1] == "ITUB4"
    assert "BOVA11" in data["path"]  # oil reaches the banks through the market
    assert [h["a"] for h in data["hops"]] == data["path"][:-1]
    assert data["weakest"]["rho"] == min(h["rho"] for h in data["hops"])
    assert body["tool_calls"][0]["result"].startswith("[R1] caminho na árvore (MST) de Brent")
    assert any("Associação, não causa" in d for d in body["disclaimers"])


def test_agent_tool_says_when_an_end_is_not_in_the_network(db: Session, monkeypatch):
    from tests.integration.test_agent import ai, ask, call, use

    add_market(db, sessions(260))
    use(
        monkeypatch,
        [
            ai(call("caminho_contagio", origem="Brent", destino="Magalu")),
            ai(call("responder", encontrou=False, resposta="Não está na rede.", ids=[])),
        ],
    )

    body = ask("Como o petróleo chega à Magalu?")

    assert body["tool_calls"][0]["result"] == "ERRO: fora da rede: 'Magalu'"


def test_a_network_view_and_a_path_in_one_answer_get_different_ids(db: Session, monkeypatch):
    from tests.integration.test_agent import ai, ask, call, use

    add_market(db, sessions(260))
    use(
        monkeypatch,
        [
            ai(
                call("rede_mercado", ativo="ITUB4"),
                call("caminho_contagio", origem="Brent", destino="ITUB4"),
            ),
            ai(call("responder", encontrou=True, resposta="Ver [R1] e [R2].", ids=["R1", "R2"])),
        ],
    )

    body = ask("Como o petróleo chega ao Itaú?")

    kinds = {c["id"]: c["kind"] for c in body["citations"]}
    assert sorted(kinds.values()) == ["network", "path"] and set(kinds) == {"R1", "R2"}
