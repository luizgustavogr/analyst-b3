"""The agent against real Postgres, with a scripted fake LLM (each call's decision is
fixed in the test) and a fake market provider: no Gemini quota, no network."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent import service as agent_service
from app.agent import tools
from app.core.config import get_settings
from app.db.models import Company, FinancialStatement, LlmCall, MarketCache, StatementLayout
from app.llm import quota
from app.main import app
from app.market import service as market_service

client = TestClient(app)


_ids = iter(range(10_000))


def call(name: str, **args) -> dict:
    # Unique ids, like a real model: LangGraph deduplicates messages by id.
    return {"name": name, "args": args, "id": f"call-{next(_ids)}", "type": "tool_call"}


def ai(*calls: dict) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=list(calls),
        usage_metadata={"input_tokens": 1000, "output_tokens": 50, "total_tokens": 1050},
    )


class ScriptedModel:
    """Returns the scripted messages in order and records the tools offered each call."""

    def __init__(self, script: list[AIMessage]):
        self.script = list(script)
        self.offered: list[list[str]] = []

    def bind_tools(self, tools, tool_choice=None):
        names = [t.name for t in tools]
        model = self

        class Bound:
            def invoke(self, messages):
                model.offered.append(names)
                return model.script.pop(0)

        return Bound()


class FakeProvider:
    model_name = "fake-agent"

    def __init__(self, script):
        self.model = ScriptedModel(script)

    def chat_model(self):
        return self.model


class FakeMarket:
    name = "fake-market"

    def __init__(self):
        self.fetches: list[tuple[str, str]] = []

    def fetch(self, kind, ticker):
        self.fetches.append((kind, ticker))
        return {
            "citacao": "Fonte: teste",
            "valuation": {"preco": 41.81, "data_preco": "2026-12-02"},
            "trimestrais": [{"ano": 2026, "trimestre": 3, "pl_ttm": 4.13, "lpa_ttm": 10.89}],
            "anuais": [{"ano": 2025, "pl": 4.76}],
        }


@pytest.fixture
def market(monkeypatch) -> FakeMarket:
    fake = FakeMarket()
    monkeypatch.setattr(market_service, "get_provider", lambda: fake)
    return fake


def use(monkeypatch, script: list[AIMessage]) -> FakeProvider:
    provider = FakeProvider(script)
    monkeypatch.setattr(agent_service, "get_provider", lambda: provider)
    return provider


@pytest.fixture
def weg(db: Session):
    c = Company(
        cvm_code="5410",
        cnpj="84429695000111",
        name="WEG SA",
        tickers=["WEGE3"],
        statement_layout=StatementLayout.INDUSTRIAL,
    )
    db.add(c)
    db.flush()
    db.add(
        FinancialStatement(
            company_id=c.id,
            report_type="ITR",
            statement="DRE",
            consolidated=True,
            reference_date=date(2026, 9, 30),
            period_start=date(2026, 7, 1),
            period_end=date(2026, 9, 30),
            account_code="3.11.01",
            account_name="Lucro",
            value=Decimal(1_665_222_000),
        )
    )
    db.commit()


def ask(question: str) -> dict:
    r = client.post("/agent", json={"question": question})
    assert r.status_code == 200, r.text
    return r.json()


def test_typical_question_costs_two_calls_and_cites_validated_ids(db: Session, weg, monkeypatch):
    use(
        monkeypatch,
        [
            ai(
                call(
                    "metricas_cvm",
                    empresa="WEG",
                    metricas=["lucro_liquido_controladores"],
                    periodo="3T26",
                )
            ),
            ai(
                call(
                    "responder",
                    encontrou=True,
                    resposta="Lucro de R$ 1,67 bilhão.",
                    ids=["F1", "F9"],
                )
            ),  # F9 was never returned: invented
        ],
    )

    body = ask("Quanto a WEG lucrou no 3T26?")

    assert body["llm_calls"] == 2
    assert body["found"] and body["grounded"]
    assert [c["id"] for c in body["citations"]] == ["F1"]
    assert "1665222000" in body["tool_calls"][0]["result"]  # exact value reaches the model
    calls = db.execute(select(LlmCall.purpose, LlmCall.status)).all()
    assert calls == [("agent", "ok"), ("agent", "ok")]


def test_the_last_allowed_call_can_only_answer(db: Session, weg, monkeypatch):
    """A model that never wants to stop is offered only `responder` on call 4."""
    provider = use(
        monkeypatch,
        [
            *[ai(call("buscar_documentos", consulta="lucro")) for _ in range(3)],
            ai(call("responder", encontrou=False, resposta="Não encontrei.", ids=[])),
        ],
    )

    body = ask("lucro da WEG?")

    assert body["llm_calls"] == get_settings().agent_max_llm_calls == 4
    assert provider.model.offered[-1] == ["responder"]
    assert "responder" in provider.model.offered[0] and len(provider.model.offered[0]) == 6
    assert body["found"] is False


def test_answer_given_together_with_other_tools_is_ignored(db: Session, weg, monkeypatch):
    provider = use(
        monkeypatch,
        [
            ai(
                call("metricas_cvm", empresa="WEG", metricas=["lucro_liquido_controladores"]),
                call("responder", encontrou=True, resposta="chute", ids=[]),
            ),
            ai(call("responder", encontrou=True, resposta="Lucro de R$ 1,67 bilhão.", ids=["F1"])),
        ],
    )

    body = ask("lucro da WEG")

    assert body["answer"] == "Lucro de R$ 1,67 bilhão."  # not the blind guess
    assert len(provider.model.offered) == 2


def test_calculator_results_are_citable(db: Session, monkeypatch):
    use(
        monkeypatch,
        [
            ai(call("calculadora", expressao="1665222000 / 10860809000 * 100")),
            ai(call("responder", encontrou=True, resposta="Margem de 15,33%.", ids=["C1"])),
        ],
    )

    body = ask("margem")

    assert body["citations"][0]["data"]["result"] == pytest.approx(15.3324, abs=1e-4)


def test_market_data_is_cached_for_the_day(db: Session, market, monkeypatch):
    def script():
        return [
            ai(call("dados_mercado", empresa_ou_ticker="Petrobras", tipo="multiplos")),
            ai(call("responder", encontrou=True, resposta="P/L 4,13", ids=["M1"])),
        ]

    use(monkeypatch, script())
    first = ask("P/L da Petrobras?")
    use(monkeypatch, script())
    ask("P/L da Petrobras?")

    assert market.fetches == [("multiplos", "PETR4")]  # most traded class; fetched once
    assert first["citations"][0]["data"]["data"]["pl_12m"] == 4.13
    assert db.scalar(select(func.count()).select_from(MarketCache)) == 1


def test_tool_errors_reach_the_model_as_text(db: Session, market, monkeypatch):
    monkeypatch.setattr(get_settings(), "market_daily_limit", 0)
    use(
        monkeypatch,
        [
            ai(
                call("dados_mercado", empresa_ou_ticker="Magazine Luiza", tipo="cotacao"),
                call("dados_mercado", empresa_ou_ticker="VALE3", tipo="cotacao"),
            ),
            ai(call("responder", encontrou=False, resposta="Indisponível.", ids=[])),
        ],
    )

    body = ask("cotações")

    results = [c["result"] for c in body["tool_calls"]]
    assert results[0].startswith("ERRO: 'Magazine Luiza' não é uma empresa")
    assert results[1].startswith("ERRO: dados de mercado indisponíveis")  # daily limit
    assert market.fetches == []


def test_a_tool_that_breaks_does_not_end_the_question(db: Session, monkeypatch):
    """An unexpected exception in a tool reaches the model as text, not as a 502,
    and its detail (paths, hosts) stays in the log, out of the API's trace."""

    def broken(expression: str) -> float:
        raise RuntimeError("secret detail: /home/app/.cache/model.onnx")

    monkeypatch.setattr(tools, "calculate", broken)
    use(
        monkeypatch,
        [
            ai(call("calculadora", expressao="1 + 1")),
            ai(call("responder", encontrou=False, resposta="Não consegui calcular.", ids=[])),
        ],
    )

    r = client.post("/agent", json={"question": "quanto é 1 + 1?"})

    assert r.status_code == 200
    result = r.json()["tool_calls"][0]["result"]
    assert result.startswith("ERRO: falha interna")
    assert "secret detail" not in r.text


def test_quota_exhausted_is_a_429(db: Session, monkeypatch):
    use(monkeypatch, [ai(call("responder", encontrou=False, resposta="x", ids=[]))])
    monkeypatch.setattr(get_settings(), "llm_daily_limit", 1)
    monkeypatch.setattr(get_settings(), "gemini_model", "fake-agent")
    quota.reserve(db, "fake-agent", "ask")

    r = client.post("/agent", json={"question": "lucro?"})

    assert r.status_code == 429


def test_parallel_tool_calls_run_safely(db: Session, weg, market, monkeypatch):
    """LangGraph runs parallel tool calls in threads: tools must not share a database
    session (the bug that broke the multi-step questions in the first agent eval)."""
    use(
        monkeypatch,
        [
            ai(
                call(
                    "metricas_cvm",
                    empresa="WEG",
                    metricas=["lucro_liquido_controladores"],
                    periodo="3T26",
                ),
                call("dados_mercado", empresa_ou_ticker="PETR4", tipo="multiplos"),
                call("dados_mercado", empresa_ou_ticker="VALE3", tipo="multiplos"),
                call("buscar_documentos", consulta="lucro"),
            ),
            ai(call("responder", encontrou=True, resposta="ok", ids=["F1", "M1", "M2"])),
        ],
    )

    body = ask("várias coisas ao mesmo tempo")

    assert not any(c["result"].startswith("ERRO") for c in body["tool_calls"])
    assert {c["id"] for c in body["citations"]} == {"F1", "M1", "M2"}  # unique ids


def test_answers_using_market_data_carry_the_providers_disclaimer(db: Session, market, monkeypatch):
    use(
        monkeypatch,
        [
            ai(call("dados_mercado", empresa_ou_ticker="PETR4", tipo="multiplos")),
            ai(call("responder", encontrou=True, resposta="P/L 4,13", ids=["M1"])),
        ],
    )

    body = ask("P/L da Petrobras?")

    assert body["disclaimers"] and "sem vínculo com a B3" in body["disclaimers"][0]


def test_answers_without_market_data_have_no_disclaimer(db: Session, weg, monkeypatch):
    use(
        monkeypatch,
        [
            ai(call("metricas_cvm", empresa="WEG", metricas=["lucro_liquido_controladores"])),
            ai(call("responder", encontrou=True, resposta="Lucro de R$ 1,67 bilhão.", ids=["F1"])),
        ],
    )

    assert ask("lucro da WEG")["disclaimers"] == []


def test_market_data_can_be_switched_off(db: Session, monkeypatch):
    """For publishing the project to other people: dados-b3's free plan is personal use."""
    monkeypatch.setattr(get_settings(), "market_data_enabled", False)
    provider = use(
        monkeypatch,
        [
            ai(call("responder", encontrou=False, resposta="Sem dados de mercado.", ids=[])),
        ],
    )

    ask("P/L da Petrobras?")

    assert "dados_mercado" not in provider.model.offered[0]
    assert "metricas_cvm" in provider.model.offered[0]


# ---------------------------------------------------------------- streaming


def stream_events(question: str) -> list[tuple[str, dict]]:
    import json

    with client.stream("POST", "/agent/stream", json={"question": question}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        text = "".join(r.iter_text())
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_stream_shows_each_step_then_the_same_result_as_agent(db: Session, weg, monkeypatch):
    use(
        monkeypatch,
        [
            ai(
                call(
                    "metricas_cvm",
                    empresa="WEG",
                    metricas=["lucro_liquido_controladores"],
                    periodo="3T26",
                )
            ),
            ai(call("responder", encontrou=True, resposta="Lucro de R$ 1,67 bilhão.", ids=["F1"])),
        ],
    )

    events = stream_events("Quanto a WEG lucrou no 3T26?")

    assert [name for name, _ in events] == ["step", "tool_result", "answering", "answer"]
    assert events[0][1]["tool"] == "metricas_cvm"
    assert "1665222000" in events[1][1]["summary"]
    answer = events[-1][1]
    assert answer["grounded"] and [c["id"] for c in answer["citations"]] == ["F1"]


def test_stream_reports_quota_exhaustion_as_an_event(db: Session, monkeypatch):
    use(monkeypatch, [ai(call("responder", encontrou=False, resposta="x", ids=[]))])
    monkeypatch.setattr(get_settings(), "llm_daily_limit", 1)
    monkeypatch.setattr(get_settings(), "gemini_model", "fake-agent")
    quota.reserve(db, "fake-agent", "ask")

    ((name, data),) = stream_events("lucro?")

    assert name == "error"
    assert data["status"] == 429 and data["retry_after"] > 0


def test_impact_tool_cites_the_price_reaction_with_its_warnings(db: Session, monkeypatch):
    from tests.integration.test_impact import add_company, add_filing, add_prices
    from tests.test_impact_study import sessions

    petro = add_company(db)
    days = sessions(200)
    add_prices(db, days, shock_at=180, shock=-0.08)
    add_filing(db, petro, "1", "Fato Relevante", days[180])
    db.commit()
    provider = use(
        monkeypatch,
        [
            ai(call("impacto_evento", empresa_ou_ticker="Petrobras", assunto="fato relevante")),
            ai(call("responder", encontrou=True, resposta="Caiu [I1].", ids=["I1"])),
        ],
    )

    body = ask("Como a Petrobras reagiu ao último fato relevante?")

    assert "impacto_evento" in provider.model.offered[0]
    (cited,) = body["citations"]
    assert cited["kind"] == "impact"
    assert cited["data"]["ticker"] == "PETR4"
    assert cited["data"]["significant"] is True
    assert "payouts_not_adjusted" in cited["data"]["flags"]  # no payout rows in this test
    result = body["tool_calls"][0]["result"]
    assert "CAR -" in result and "significativo" in result
    assert any("não prova de causa" in d for d in body["disclaimers"])
