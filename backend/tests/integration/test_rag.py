"""RAG against real Postgres: quota guard, derived 4th quarter, filtered retrieval,
and the full /ask flow with a fake LLM (no Gemini quota spent in tests)."""

import threading
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Chunk,
    Company,
    Document,
    DocumentStatus,
    FinancialStatement,
    LlmCall,
    StatementLayout,
)
from app.db.session import SessionLocal
from app.embedding.encoder import get_encoder
from app.llm import quota
from app.main import app
from app.rag import service
from app.rag.chain import LlmAnswer
from app.rag.facts import find_facts
from app.rag.query import Period, QuestionScope, interpret
from app.rag.retriever import search

client = TestClient(app)

# ---------------------------------------------------------------- data helpers


def company(db: Session, code="9512", ticker="PETR3", name="PETROBRAS") -> Company:
    c = Company(
        cvm_code=code,
        cnpj=code.zfill(14),
        name=name,
        tickers=[ticker],
        statement_layout=StatementLayout.INDUSTRIAL,
    )
    db.add(c)
    db.flush()
    return c


def net_income(db: Session, c: Company, start: date, end: date, value: int, ref: date, report):
    db.add(
        FinancialStatement(
            company_id=c.id,
            report_type=report,
            statement="DRE",
            consolidated=True,
            reference_date=ref,
            period_start=start,
            period_end=end,
            account_code="3.11.01",
            account_name="Atribuído a Sócios da Controladora",
            value=Decimal(value),
        )
    )


def document_with_chunks(
    db: Session, c: Company, ref: date, texts: list[str], source_id: str
) -> Document:
    doc = Document(
        company_id=c.id,
        source="ipe",
        source_id=source_id,
        doc_type="Press-release",
        title=f"Release {source_id}",
        reference_date=ref,
        source_url=f"https://rad/{source_id}",
        storage_key=f"k/{source_id}",
        status=DocumentStatus.EMBEDDED,
    )
    db.add(doc)
    db.flush()
    vectors = get_encoder().embed_passages(texts)
    for i, (t, v) in enumerate(zip(texts, vectors, strict=True)):
        db.add(
            Chunk(
                document_id=doc.id,
                chunk_index=i,
                content=t,
                page_start=i + 1,
                page_end=i + 1,
                embedding=v.tolist(),
                embedding_model="test",
            )
        )
    db.commit()
    return doc


# ---------------------------------------------------------------- quota guard


@pytest.fixture
def small_quota(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_daily_limit", 3)
    monkeypatch.setattr(settings, "llm_minute_limit", 100)
    return settings


def test_quota_refuses_calls_past_the_daily_limit(db: Session, small_quota):
    for _ in range(3):
        quota.reserve(db, "m", "ask")

    with pytest.raises(quota.QuotaExceeded) as exc:
        quota.reserve(db, "m", "ask")

    assert exc.value.scope == "daily"
    assert 0 < exc.value.retry_after_seconds <= 24 * 3600 + 1
    assert db.scalar(select(func.count()).select_from(LlmCall)) == 3  # refused one not logged


def test_quota_refuses_calls_past_the_minute_limit(db: Session, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_minute_limit", 2)
    quota.reserve(db, "m", "ask")
    quota.reserve(db, "m", "ask")

    with pytest.raises(quota.QuotaExceeded) as exc:
        quota.reserve(db, "m", "ask")

    assert exc.value.scope == "per-minute"


def test_quota_holds_under_concurrency(db: Session, small_quota):
    """20 requests at once must not get past a limit of 3 (advisory lock)."""
    results: list[str] = []

    def attempt() -> None:
        with SessionLocal() as session:
            try:
                quota.reserve(session, "m", "ask")
                results.append("ok")
            except quota.QuotaExceeded:
                results.append("refused")

    threads = [threading.Thread(target=attempt) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("ok") == 3
    assert db.scalar(select(func.count()).select_from(LlmCall)) == 3


def test_failed_calls_still_count(db: Session, small_quota):
    """Google counts every attempt, so the guard does too."""
    call_id = quota.reserve(db, "m", "ask")
    quota.finish(db, call_id, "error")

    assert quota.usage(db, model="m").calls_today == 1


# ---------------------------------------------------------------- derived 4th quarter


def test_fourth_quarter_is_derived_from_year_minus_nine_months(db: Session):
    c = company(db)
    net_income(db, c, date(2025, 1, 1), date(2025, 9, 30), 94_566, date(2025, 9, 30), "ITR")
    net_income(db, c, date(2025, 1, 1), date(2025, 12, 31), 110_129, date(2025, 12, 31), "DFP")
    db.commit()

    (fact,) = find_facts(
        db, QuestionScope("PETR3", Period("quarter", 2025, 4), ("lucro_liquido_controladores",))
    )

    assert fact.value == Decimal(15_563)  # matches Petrobras's own 4T25 release
    assert fact.derived
    assert fact.period_label == "4T25 (01/10/2025 a 31/12/2025)"
    assert "calculado" in fact.prompt_line()


def test_filed_quarter_is_never_shadowed_by_a_derived_one(db: Session):
    c = company(db)
    net_income(db, c, date(2025, 1, 1), date(2025, 9, 30), 90, date(2025, 9, 30), "ITR")
    net_income(db, c, date(2025, 1, 1), date(2025, 12, 31), 120, date(2025, 12, 31), "DFP")
    net_income(db, c, date(2025, 10, 1), date(2025, 12, 31), 31, date(2025, 12, 31), "DFP")
    db.commit()

    rows = db.execute(
        text(
            "SELECT value, is_derived FROM company_metrics "
            "WHERE metric = 'lucro_liquido_controladores' AND months = 3"
        )
    ).all()

    assert [(r.value, r.is_derived) for r in rows] == [(31, False)]


def test_year_question_gets_the_twelve_month_figure(db: Session):
    c = company(db)
    net_income(db, c, date(2025, 1, 1), date(2025, 12, 31), 110_129, date(2025, 12, 31), "DFP")
    db.commit()

    (fact,) = find_facts(db, interpret("lucro líquido da Petrobras em 2025"))

    assert (fact.value, fact.period_label) == (Decimal(110_129), "ano de 2025")


# ---------------------------------------------------------------- retrieval


def test_retrieval_respects_company_and_quarter(db: Session):
    petro = company(db)
    weg = company(db, "5410", "WEGE3", "WEG")
    texto = "O lucro líquido do trimestre foi de R$ 15,6 bilhões."
    document_with_chunks(db, petro, date(2025, 12, 31), [texto], "p4t25")
    document_with_chunks(db, petro, date(2025, 9, 30), [texto], "p3t25")
    document_with_chunks(db, weg, date(2025, 12, 31), [texto], "w4t25")

    rows = search(
        db,
        "lucro líquido da Petrobras no 4T25",
        interpret("lucro líquido da Petrobras no 4T25"),
        top_k=8,
        candidates=50,
    )

    assert [(r.ticker, r.reference_date) for r in rows] == [("PETR3", date(2025, 12, 31))]


def test_latest_means_the_most_recent_periodic_report_of_that_company(db: Session):
    petro = company(db)
    for ref in (date(2025, 9, 30), date(2025, 12, 31)):
        document_with_chunks(db, petro, ref, ["Resultado do trimestre."], f"p{ref}")

    rows = search(db, "resultado", QuestionScope("PETR3", Period("latest")), top_k=8, candidates=50)

    assert {r.reference_date for r in rows} == {date(2025, 12, 31)}


# ---------------------------------------------------------------- /ask with a fake LLM


class FakeProvider:
    model_name = "fake-model"

    def __init__(self, answer: LlmAnswer | None = None, error: Exception | None = None):
        self.answer = answer
        self.error = error
        self.prompts: list[str] = []

    def structured(self, schema):
        def respond(prompt_value):
            self.prompts.append(prompt_value.to_string())
            if self.error:
                raise self.error
            raw = AIMessage(
                content="{}",
                usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
            )
            return {"raw": raw, "parsed": self.answer, "parsing_error": None}

        return RunnableLambda(respond)


@pytest.fixture
def petrobras_4t25(db: Session):
    c = company(db)
    net_income(db, c, date(2025, 1, 1), date(2025, 9, 30), 94_566_000_000, date(2025, 9, 30), "ITR")
    net_income(
        db, c, date(2025, 1, 1), date(2025, 12, 31), 110_129_000_000, date(2025, 12, 31), "DFP"
    )
    document_with_chunks(
        db,
        c,
        date(2025, 12, 31),
        ["O lucro líquido sem eventos exclusivos foi de R$ 17 bilhões no 4T25."],
        "rel",
    )


def use(monkeypatch, provider: FakeProvider) -> FakeProvider:
    monkeypatch.setattr(service, "get_provider", lambda: provider)
    return provider


def test_ask_answers_with_validated_citations(db: Session, petrobras_4t25, monkeypatch):
    fake = use(
        monkeypatch,
        FakeProvider(
            LlmAnswer(
                found=True,
                answer="O lucro foi de R$ 15,56 bilhões (calculado).",
                fact_ids=["F1"],
                passage_ids=["P1", "P9"],  # P9 was never given: an invented citation
            )
        ),
    )

    r = client.post("/ask", json={"question": "Qual foi o lucro líquido da Petrobras no 4T25?"})

    assert r.status_code == 200
    body = r.json()
    assert body["found"] and body["grounded"]
    assert [p["id"] for p in body["passages"]] == ["P1"]  # P9 dropped
    assert body["facts"][0]["value"] == "R$ 15,56 bilhões"
    assert body["facts"][0]["derived"] is True
    assert body["interpretation"] == {
        "ticker": "PETR3",
        "period": "4T25",
        "metrics": ["lucro_liquido_controladores", "lucro_liquido"],
        "tickers": ["PETR3"],
    }
    assert "F1" in fake.prompts[0] and "[P1]" in fake.prompts[0]
    call = db.scalar(select(LlmCall))
    assert (call.status, call.input_tokens, call.output_tokens) == ("ok", 100, 20)


def test_answer_without_any_valid_citation_is_not_grounded(
    db: Session, petrobras_4t25, monkeypatch
):
    use(
        monkeypatch,
        FakeProvider(
            LlmAnswer(found=True, answer="Foi R$ 99 bilhões.", fact_ids=["F7"], passage_ids=[])
        ),
    )

    body = client.post("/ask", json={"question": "lucro da Petrobras no 4T25"}).json()

    assert body["found"] is True
    assert body["grounded"] is False


def test_nothing_found_costs_no_llm_call(db: Session, monkeypatch):
    fake = use(monkeypatch, FakeProvider())

    body = client.post("/ask", json={"question": "Qual o lucro da Petrobras no 4T25?"}).json()

    assert body["found"] is False
    assert fake.prompts == []
    assert db.scalar(select(func.count()).select_from(LlmCall)) == 0


def test_llm_failure_is_a_502_and_is_recorded(db: Session, petrobras_4t25, monkeypatch):
    use(monkeypatch, FakeProvider(error=RuntimeError("503 from Google")))

    r = client.post("/ask", json={"question": "lucro da Petrobras no 4T25"})

    assert r.status_code == 502
    assert db.scalar(select(LlmCall.status)) == "error"


def test_quota_exhausted_is_a_429_with_retry_after(
    db: Session, petrobras_4t25, monkeypatch, small_quota
):
    use(monkeypatch, FakeProvider(LlmAnswer(found=False, answer="x", fact_ids=[], passage_ids=[])))
    for _ in range(3):
        quota.reserve(db, "fake-model", "ask")

    r = client.post("/ask", json={"question": "lucro da Petrobras no 4T25"})

    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_usage_reports_todays_calls(db: Session, monkeypatch):
    monkeypatch.setattr(get_settings(), "eval_judge_model", "separate-judge")
    quota.reserve(db, get_settings().gemini_model, "ask")
    quota.reserve(db, "separate-judge", "eval-judge")  # other pool: not counted

    body = client.get("/usage").json()

    assert body["calls_today"] == 1
    assert body["daily_limit"] == get_settings().llm_daily_limit


def test_each_model_has_its_own_quota_pool(db: Session, monkeypatch):
    """A separate judge model (e.g. gemini-3.8-flash, 20/day) must not spend the answering
    model's quota, and its own small limit must hold."""
    settings = get_settings()
    monkeypatch.setattr(settings, "eval_judge_daily_limit", 2)
    monkeypatch.setattr(settings, "eval_judge_model", "separate-judge")
    for _ in range(2):
        quota.reserve(db, settings.eval_judge_model, "eval-judge")

    with pytest.raises(quota.QuotaExceeded):
        quota.reserve(db, settings.eval_judge_model, "eval-judge")
    quota.reserve(db, settings.gemini_model, "ask")  # the answering model is unaffected

    assert quota.usage(db, model=settings.eval_judge_model).calls_today == 2
    assert quota.usage(db).calls_today == 1


def test_judge_sharing_the_answering_model_keeps_the_full_limit(db: Session, monkeypatch):
    """When the answering model also judges, /ask must keep its 450/day, not the
    small separate-judge limit."""
    settings = get_settings()
    monkeypatch.setattr(settings, "eval_judge_model", settings.gemini_model)

    assert quota.limits_for(settings.gemini_model) == (
        settings.llm_daily_limit,
        settings.llm_minute_limit,
    )


# ---------------------------------------------------------------- comparisons


def test_comparison_searches_each_company_and_splits_the_passages(db: Session):
    petro = company(db)
    vale = company(db, "4170", "VALE3", "VALE")
    texto = "O lucro líquido do ano foi recorde."
    # Many Vale passages that could crowd out Petrobras in a single search.
    for i in range(6):
        document_with_chunks(db, vale, date(2025, 12, 31), [f"{texto} Vale {i}"], f"v{i}")
    document_with_chunks(db, petro, date(2025, 12, 31), [texto], "p")

    rows = search(
        db,
        "Quem lucrou mais em 2025, Petrobras ou Vale?",
        interpret("Quem lucrou mais em 2025, Petrobras ou Vale?"),
        top_k=8,
        candidates=50,
    )

    assert rows[0].ticker == "PETR3"  # interleaved, in the order of mention
    assert {r.ticker for r in rows} == {"PETR3", "VALE3"}
    assert len(rows) <= 8


def test_comparison_brings_facts_for_each_company_with_unique_ids(db: Session):
    petro = company(db)
    vale = company(db, "4170", "VALE3", "VALE")
    for c, value in ((petro, 110_129_000_000), (vale, 13_814_000_000)):
        net_income(db, c, date(2025, 1, 1), date(2025, 12, 31), value, date(2025, 12, 31), "DFP")
    db.commit()

    facts = find_facts(db, interpret("Lucro líquido de 2025: Petrobras ou Vale?"))

    assert [(f.id, f.ticker) for f in facts] == [("F1", "PETR3"), ("F2", "VALE3")]
