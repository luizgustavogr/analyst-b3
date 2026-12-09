"""Scores the agent on its own question set (eval/agent_questions.yaml).

Only the answer layer applies (the agent interprets and retrieves by itself).
Market figures and the live labels (network, macro events, filings' impact, see
app/eval/live.py) are resolved at evaluation time from the same daily cache
the agent reads: prices change every day, so the check is "did the agent report
the value its source gives today, for the right ticker and field".
"""

from typing import Any

from sqlalchemy.orm import Session

from app.agent.service import run_agent
from app.core.config import get_settings
from app.core.logging import get_logger
from app.eval import live, metrics
from app.eval.dataset import EvalQuestion, MarketNumber
from app.eval.runner import BudgetError, _waiting_for_minute_limit
from app.llm import quota
from app.market.service import get_market_data

log = get_logger(__name__)


def check_budget(db: Session, questions: list[EvalQuestion]) -> int:
    """Worst case: every question uses the full cap of LLM calls."""
    s = get_settings()
    needed = len(questions) * s.agent_max_llm_calls
    u = quota.usage(db)
    if needed > u.daily_limit - u.calls_today:
        raise BudgetError(
            f"{s.gemini_model}: up to {needed} calls needed, "
            f"{u.daily_limit - u.calls_today} left today"
        )
    return needed


def _brazilian(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def _market_expected(db: Session, m: MarketNumber) -> str | None:
    try:
        data = get_market_data(db, m.tipo, m.ticker).data
    except Exception as exc:  # provider down: the check can't be made
        log.warning("eval_market_label_unavailable", ticker=m.ticker, error=repr(exc))
        return None
    value = data.get(m.field)
    return _brazilian(value) if isinstance(value, int | float) else None


def _score(db: Session, q: EvalQuestion) -> dict[str, Any]:
    try:
        result = _waiting_for_minute_limit(lambda: run_agent(db, q.question, purpose="eval-agent"))
    except Exception as exc:
        log.warning("eval_agent_failed", id=q.id, error=repr(exc))
        return {"error": f"agent: {exc}"[:300]}

    kinds = sorted({c.kind for c in result.citations})
    out: dict[str, Any] = {
        "answer": result.answer,
        "found": result.found,
        "grounded": result.grounded,
        "llm_calls": result.llm_calls,
        "elapsed_ms": result.elapsed_ms,
        "llm_ms": result.llm_ms,
        "tools": [c.tool for c in result.tool_calls],
        "cited_kinds": kinds,
    }
    if not q.answerable:
        out["refusal_ok"] = not result.found
        out["score"] = 1.0 if out["refusal_ok"] else 0.0
        return out

    numbers = {
        n: any(metrics.number_present(alt, result.answer) for alt in n.split("|"))
        for n in q.numbers
    }
    for m in q.market_numbers:
        expected = _market_expected(db, m)
        label = f"{m.ticker}.{m.tipo}.{m.field}={expected}"
        numbers[label] = expected is not None and metrics.number_present(expected, result.answer)
    for lv in q.live:
        tokens = live.resolve(db, lv)
        target = "-".join(x for x in (lv.a, lv.b, lv.event) if x)
        if tokens is None:
            numbers[f"{lv.kind}:{target}=unavailable"] = False
            continue
        for token in tokens:
            numbers[f"{lv.kind}:{target}={token}"] = live.present(token, result.answer)
    out["numbers"] = numbers
    if q.cites:
        out["citation_ok"] = set(q.cites) <= set(kinds)
    ok = result.found and all(numbers.values()) and out.get("citation_ok", True)
    out["score"] = 1.0 if ok else 0.0
    return out


def run(db: Session, questions: list[EvalQuestion]) -> list[dict[str, Any]]:
    check_budget(db, questions)
    results = []
    for q in questions:
        results.append(
            {
                "id": q.id,
                "category": q.category,
                "question": q.question,
                "answerable": q.answerable,
                "generation": _score(db, q),
            }
        )
        log.info("eval_question_done", id=q.id)
    return results
