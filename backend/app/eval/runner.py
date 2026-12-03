"""Runs the question set layer by layer and scores each question."""

import time
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.eval import metrics
from app.eval.dataset import EvalQuestion
from app.eval.judge import VERDICT_SCORE, build_judge, judge_inputs, judge_provider
from app.llm import quota
from app.rag.query import interpret
from app.rag.retriever import search
from app.rag.service import answer_question

log = get_logger(__name__)
LAYERS = ("interpretation", "retrieval", "generation")
MAX_MINUTE_WAITS = 10


class BudgetError(RuntimeError):
    """Not enough LLM quota left today for a complete run."""


def _waiting_for_minute_limit[T](fn: Callable[[], T]) -> T:
    """The per-minute limit is expected during a run: wait it out, don't fail."""
    for _ in range(MAX_MINUTE_WAITS):
        try:
            return fn()
        except quota.QuotaExceeded as exc:
            if exc.scope != "per-minute":
                raise
            log.info("eval_waiting_minute_limit", seconds=exc.retry_after_seconds)
            time.sleep(exc.retry_after_seconds)
    return fn()


def check_budget(db: Session, questions: list[EvalQuestion], use_judge: bool) -> dict[str, int]:
    """Refuses to start a run the quota can't finish: a half run isn't comparable."""
    s = get_settings()
    needs = {s.gemini_model: len(questions)}
    if use_judge:
        # Added, not assigned: the judge may be the answering model itself.
        judged = sum(1 for q in questions if q.judge)
        needs[s.eval_judge_model] = needs.get(s.eval_judge_model, 0) + judged
    for model, needed in needs.items():
        u = quota.usage(db, model=model)
        left = u.daily_limit - u.calls_today
        if needed > left:
            raise BudgetError(
                f"{model}: this run needs {needed} calls, {left} left today "
                f"(resets at {u.resets_at:%Y-%m-%d %H:%M} UTC)"
            )
    return needs


def _interpretation(q: EvalQuestion) -> dict[str, Any]:
    got = interpret(q.question)
    period = got.period.label if got.period else None
    return {
        "got": {"ticker": got.ticker, "period": period, "metrics": list(got.metrics)},
        "ticker_ok": got.ticker == q.expect.ticker,
        "period_ok": period == q.expect.period,
        "metrics_ok": set(q.expect.metrics) <= set(got.metrics),
    }


def _retrieval(db: Session, q: EvalQuestion) -> dict[str, Any] | None:
    if not q.sources:
        return None
    s = get_settings()
    rows = search(
        db, q.question, interpret(q.question), top_k=s.rag_top_k, candidates=s.rag_candidates
    )
    db.rollback()  # search uses SET LOCAL
    rank = metrics.first_hit_rank(
        ((r.source_id, r.page_start, r.page_end) for r in rows), q.sources
    )
    return {"rank": rank, "hit_at_3": rank is not None and rank <= 3, "hit_at_k": rank is not None}


def _judge(db: Session, q: EvalQuestion, answer: str) -> dict[str, Any]:
    provider = judge_provider()

    def call() -> dict[str, Any]:
        call_id = quota.reserve(db, provider.model_name, "eval-judge")
        try:
            out = build_judge(provider).invoke(
                judge_inputs(q.question, q.reference or "", q.key_points, answer)
            )
        except Exception:
            quota.finish(db, call_id, "error")
            raise
        verdict = out.get("parsed")
        quota.finish(db, call_id, "ok" if verdict else "error")
        if verdict is None:
            raise RuntimeError(f"judge returned no verdict: {out.get('parsing_error')!r}")
        return verdict.model_dump()

    return _waiting_for_minute_limit(call)


def _generation(db: Session, q: EvalQuestion, use_judge: bool) -> dict[str, Any]:
    # A failed call (e.g. Google's "503 high demand") is recorded, not retried: no
    # extra quota is spent. The question is left out of the scores and the run is
    # marked incomplete.
    try:
        result = _waiting_for_minute_limit(lambda: answer_question(db, q.question, purpose="eval"))
    except Exception as exc:
        log.warning("eval_answer_failed", id=q.id, error=repr(exc))
        return {"error": f"answer: {exc}"[:300]}
    out: dict[str, Any] = {
        "answer": result.answer,
        "found": result.found,
        "grounded": result.grounded,
        "elapsed_ms": result.elapsed_ms,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "cited_facts": [f.metric for f in result.facts],
        "cited_passages": [
            {"source_id": p.source_id, "pages": p.pages, "title": p.title} for p in result.passages
        ],
    }
    if not q.answerable:
        out["refusal_ok"] = not result.found
        out["score"] = 1.0 if out["refusal_ok"] else 0.0
        return out

    # "15,56|15.563": the same number in alternative forms (R$ bi from the CVM fact,
    # R$ millions from a release); any of them counts.
    out["numbers"] = {
        n: any(metrics.number_present(alt, result.answer) for alt in n.split("|"))
        for n in q.numbers
    }
    numbers_ok = all(out["numbers"].values())
    expected_citation = bool(q.sources or q.facts)
    if expected_citation:
        cited_source = any(
            metrics.hits_source(p.source_id, *_page_range(p.pages), e)
            for p in result.passages
            for e in q.sources
        )
        out["citation_ok"] = cited_source or bool(set(q.facts) & set(out["cited_facts"]))
    if q.judge and use_judge and result.found:
        try:
            out["judge"] = _judge(db, q, result.answer)
        except Exception as exc:
            log.warning("eval_judge_failed", id=q.id, error=repr(exc))
            out["error"] = f"judge: {exc}"[:300]
            return out

    if not result.found:
        out["score"] = 0.0  # a false refusal
    else:
        parts = [1.0 if numbers_ok else 0.0] if q.numbers else []
        if "judge" in out:
            parts.append(VERDICT_SCORE[out["judge"]["verdict"]])
        out["score"] = min(parts) if parts else (1.0 if result.grounded else 0.0)
    return out


def _page_range(pages: str) -> tuple[int, int]:
    start, _, end = pages.partition("-")
    return int(start), int(end or start)


def run(
    db: Session,
    questions: list[EvalQuestion],
    layers: tuple[str, ...] = LAYERS,
    use_judge: bool = True,
) -> list[dict[str, Any]]:
    if "generation" in layers:
        check_budget(db, questions, use_judge)
    results = []
    for q in questions:
        item: dict[str, Any] = {
            "id": q.id,
            "category": q.category,
            "question": q.question,
            "answerable": q.answerable,
        }
        if "interpretation" in layers:
            item["interpretation"] = _interpretation(q)
        if "retrieval" in layers:
            item["retrieval"] = _retrieval(db, q)
        if "generation" in layers:
            item["generation"] = _generation(db, q, use_judge)
        results.append(item)
        log.info("eval_question_done", id=q.id)
    return results
