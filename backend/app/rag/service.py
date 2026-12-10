"""answer_question: interpret -> retrieve passages + facts -> one LLM call -> cited answer.

One Gemini call per question at most (the free tier allows 500/day), and none
when nothing relevant was found.
"""

import time
from datetime import date
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.language import DEFAULT_LANGUAGE, Language
from app.core.logging import get_logger
from app.llm import quota
from app.llm.provider import get_provider
from app.rag.chain import NOT_FOUND, LlmAnswer, build_chain, format_inputs
from app.rag.citations import inline_ids, reconcile
from app.rag.facts import Fact, find_facts
from app.rag.query import QuestionScope, interpret
from app.rag.retriever import HybridRetriever

log = get_logger(__name__)


class LLMFailed(RuntimeError):
    """The model call failed or returned something unusable."""


class PassageCitation(BaseModel):
    id: str
    document_id: int
    source_id: str  # CVM's id for the filing (stable across database rebuilds)
    ticker: str
    doc_type: str
    title: str | None
    reference_date: date
    pages: str
    source_url: str


class FactCitation(BaseModel):
    id: str
    metric: str
    value: str
    period: str
    source: str
    derived: bool


class Interpretation(BaseModel):
    ticker: str | None
    period: str | None
    metrics: list[str]
    # Every company named; two or more = a comparison, searched company by company.
    tickers: list[str]


class AskResult(BaseModel):
    question: str
    answer: str
    found: bool
    # found AND at least one citation that was really given to the model.
    grounded: bool
    facts: list[FactCitation]
    passages: list[PassageCitation]
    interpretation: Interpretation
    model: str | None
    input_tokens: int | None = None
    output_tokens: int | None = None
    elapsed_ms: int


def _interpretation(scope: QuestionScope, language: Language) -> Interpretation:
    return Interpretation(
        ticker=scope.ticker,
        period=scope.period.label_in(language) if scope.period else None,
        metrics=list(scope.metrics),
        tickers=list(scope.tickers),
    )


def _passage_citation(pid: str, metadata: dict[str, Any]) -> PassageCitation:
    start, end = metadata["page_start"], metadata["page_end"]
    return PassageCitation(
        id=pid,
        document_id=metadata["document_id"],
        source_id=metadata["source_id"],
        ticker=metadata["ticker"],
        doc_type=metadata["doc_type"],
        title=metadata["title"],
        reference_date=metadata["reference_date"],
        pages=str(start) if start == end else f"{start}-{end}",
        source_url=metadata["source_url"],
    )


def _fact_citation(fact: Fact) -> FactCitation:
    return FactCitation(
        id=fact.id,
        metric=fact.metric,
        value=fact.value_text,
        period=fact.period_label,
        source=fact.source,
        derived=fact.derived,
    )


def answer_question(
    db: Session,
    question: str,
    purpose: str = "ask",
    language: Language = DEFAULT_LANGUAGE,
) -> AskResult:
    """The answer, its figures and labels in `language`; the filings stay in Portuguese."""
    started = time.monotonic()
    settings = get_settings()
    scope = interpret(question)
    retriever = HybridRetriever(
        db=db, scope=scope, top_k=settings.rag_top_k, candidates=settings.rag_candidates
    )
    passages = {f"P{i}": doc for i, doc in enumerate(retriever.invoke(question), start=1)}
    facts = find_facts(db, scope, language)

    def elapsed() -> int:
        return int((time.monotonic() - started) * 1000)

    if not passages and not facts:
        # Nothing to ground an answer on: don't spend a Gemini call to hear "not found".
        return AskResult(
            question=question,
            answer=NOT_FOUND[language],
            found=False,
            grounded=False,
            facts=[],
            passages=[],
            interpretation=_interpretation(scope, language),
            model=None,
            elapsed_ms=elapsed(),
        )

    provider = get_provider()
    call_id = quota.reserve(db, provider.model_name, purpose)  # may raise QuotaExceeded
    try:
        out = build_chain(provider, language).invoke(format_inputs(question, facts, passages))
    except Exception as exc:
        quota.finish(db, call_id, "error")
        raise LLMFailed(f"LLM call failed: {exc!r}") from exc

    usage = getattr(out.get("raw"), "usage_metadata", None) or {}
    parsed: LlmAnswer | None = out.get("parsed")
    quota.finish(
        db,
        call_id,
        "ok" if parsed is not None else "error",
        usage.get("input_tokens"),
        usage.get("output_tokens"),
    )
    if parsed is None:
        raise LLMFailed(f"LLM answer didn't match the schema: {out.get('parsing_error')!r}")

    # Only citations of ids that were really in the prompt survive, in the text and in
    # the lists; a valid id cited only in the text joins the citations.
    fact_by_id = {f.id: f for f in facts}
    valid = fact_by_id.keys() | passages.keys()
    listed = [*parsed.fact_ids, *parsed.passage_ids]
    answer, cited = reconcile(parsed.answer, listed, valid)
    cited_facts = [fact_by_id[i] for i in cited if i in fact_by_id]
    cited_passages = [i for i in cited if i in passages]
    invented = set(listed + inline_ids(parsed.answer)) - valid
    if invented:
        log.warning("llm_invented_citations", ids=sorted(invented), question=question)

    grounded = parsed.found and bool(cited_facts or cited_passages)
    return AskResult(
        question=question,
        answer=answer,
        found=parsed.found,
        grounded=grounded,
        facts=[_fact_citation(f) for f in cited_facts],
        passages=[_passage_citation(pid, passages[pid].metadata) for pid in cited_passages],
        interpretation=_interpretation(scope, language),
        model=provider.model_name,
        input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"),
        elapsed_ms=elapsed(),
    )
