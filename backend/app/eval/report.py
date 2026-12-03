"""Scores per layer, comparison with the baseline, and the Markdown report."""

import json
from pathlib import Path
from typing import Any

from app.eval.metrics import mean

EVAL_DIR = Path(__file__).resolve().parents[2] / "eval"
RUNS_DIR = EVAL_DIR / "runs"

# (label, key, higher is better)
METRICS = [
    ("Interpretation: company", "interpretation.ticker", True),
    ("Interpretation: period", "interpretation.period", True),
    ("Interpretation: metrics", "interpretation.metrics", True),
    ("Retrieval: hit@3", "retrieval.hit_at_3", True),
    ("Retrieval: hit@k (passages sent to the LLM)", "retrieval.hit_at_k", True),
    ("Retrieval: MRR", "retrieval.mrr", True),
    ("Answers: overall score", "generation.score", True),
    ("Answers: answerable questions", "generation.answerable_score", True),
    ("Answers: correct refusals", "generation.refusal", True),
    ("Answers: false refusals", "generation.false_refusal", False),
    ("Answers: right citation", "generation.citation", True),
    ("Answers: grounded", "generation.grounded", True),
    ("Answers: judge score (open text)", "generation.judge", True),
    ("Agent: LLM calls per question (mean)", "agent.llm_calls_mean", False),
    ("Agent: LLM calls per question (max)", "agent.llm_calls_max", False),
    ("Agent: latency per question, median (s)", "agent.latency_median_s", False),
]


def _avg(items: list[dict], test) -> float | None:
    return mean([1.0 if test(i) else 0.0 for i in items])


def summarize(results: list[dict[str, Any]]) -> dict[str, float | None]:
    s: dict[str, float | None] = {}
    interp = [r["interpretation"] for r in results if r.get("interpretation")]
    s["interpretation.ticker"] = _avg(interp, lambda i: i["ticker_ok"])
    s["interpretation.period"] = _avg(interp, lambda i: i["period_ok"])
    s["interpretation.metrics"] = _avg(interp, lambda i: i["metrics_ok"])

    retr = [r["retrieval"] for r in results if r.get("retrieval")]
    s["retrieval.hit_at_3"] = _avg(retr, lambda i: i["hit_at_3"])
    s["retrieval.hit_at_k"] = _avg(retr, lambda i: i["hit_at_k"])
    s["retrieval.mrr"] = mean([1 / i["rank"] if i["rank"] else 0.0 for i in retr])

    # Questions whose LLM call failed are neither right nor wrong: left out.
    gen = [
        (r, r["generation"])
        for r in results
        if r.get("generation") and "error" not in r["generation"]
    ]
    answerable = [g for r, g in gen if r["answerable"]]
    refusals = [g for r, g in gen if not r["answerable"]]
    s["generation.score"] = mean([g["score"] for _, g in gen])
    s["generation.answerable_score"] = mean([g["score"] for g in answerable])
    s["generation.refusal"] = _avg(refusals, lambda g: g["refusal_ok"])
    s["generation.false_refusal"] = _avg(answerable, lambda g: not g["found"])
    s["generation.citation"] = _avg(
        [g for g in answerable if "citation_ok" in g and g["found"]], lambda g: g["citation_ok"]
    )
    s["generation.grounded"] = _avg([g for _, g in gen if g["found"]], lambda g: g["grounded"])
    s["generation.judge"] = mean(
        [
            {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}[g["judge"]["verdict"]]
            for _, g in gen
            if "judge" in g
        ]
    )
    calls = [g["llm_calls"] for _, g in gen if "llm_calls" in g]
    if calls:
        latencies = sorted(g["elapsed_ms"] / 1000 for _, g in gen if "elapsed_ms" in g)
        s["agent.llm_calls_mean"] = mean(calls)
        s["agent.llm_calls_max"] = float(max(calls))
        s["agent.latency_median_s"] = latencies[len(latencies) // 2]
    return s


def _fmt(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def _delta(now: float | None, before: float | None, higher_is_better: bool) -> str:
    if now is None or before is None:
        return ""
    d = now - before
    if abs(d) < 0.005:
        return "="
    good = (d > 0) == higher_is_better
    return f"{'+' if d > 0 else ''}{d:.2f} {'▲' if good else '▼'}"


def _failures(results: list[dict[str, Any]]) -> list[str]:
    lines = []
    for r in results:
        problems = []
        i = r.get("interpretation")
        if i and not (i["ticker_ok"] and i["period_ok"] and i["metrics_ok"]):
            got = i["got"]
            problems.append(
                f"interpretation got ticker={got['ticker']} period={got['period']} "
                f"metrics={got['metrics']}"
            )
        rt = r.get("retrieval")
        if rt and not rt["hit_at_k"]:
            problems.append("no passage with the answer among those sent to the LLM")
        g = r.get("generation")
        if g and "error" in g:
            problems.append(f"ERROR, not scored: {g['error']}")
        elif g and g["score"] < 1:
            if not r["answerable"] and not g["refusal_ok"]:
                problems.append("answered when it should have refused")
            elif r["answerable"] and not g["found"]:
                problems.append("refused an answerable question")
            missing = [n for n, ok in g.get("numbers", {}).items() if not ok]
            if missing:
                problems.append(f"missing numbers {missing}")
            if "judge" in g and g["judge"]["verdict"] != "correct":
                j = g["judge"]
                problems.append(
                    f"judge: {j['verdict']} ({j['reason']}; missing: {j['missing_points']}; "
                    f"unsupported: {j['unsupported_claims']})"
                )
        if g and g.get("citation_ok") is False and g["found"]:
            problems.append(
                f"cited {g.get('cited_passages') or g.get('cited_facts') or g.get('cited_kinds')}, "
                "not the expected source"
            )
        if problems:
            lines.append(f"- **{r['id']}** ({r['question']}): " + "; ".join(problems))
            if g and "answer" in g:
                lines.append(f"  - answer: {g['answer'][:300]}")
    return lines


def to_markdown(run: dict[str, Any], baseline: dict[str, Any] | None = None) -> str:
    s, b = run["summary"], (baseline or {}).get("summary", {})
    out = [
        f"# Evaluation run {run['name']}",
        "",
        f"{run['questions']} questions · layers: {', '.join(run['layers'])} · "
        f"judge: {run['judge_model'] or 'off'} · LLM calls: {run.get('llm_calls', 0)}",
        "",
        *(
            [
                "**Self-judged:** the judge is the answering model itself; open-text "
                "scores may be inflated (self-preference bias).",
                "",
            ]
            if run.get("judge_model") and run["judge_model"] == run.get("model")
            else []
        ),
        *(
            [
                f"**Incomplete: {run['errors']} question(s) failed and are not scored.** "
                "This run can't become the baseline.",
                "",
            ]
            if run.get("errors")
            else []
        ),
        f"| Metric | Value | vs. baseline ({baseline['name']}) |"
        if baseline
        else "| Metric | Value |",
        "| --- | --- | --- |" if baseline else "| --- | --- |",
    ]
    for label, key, higher in METRICS:
        if key in s and s[key] is not None:
            row = f"| {label} | {_fmt(s[key])} |"
            if baseline:
                row += f" {_delta(s[key], b.get(key), higher)} |"
            out.append(row)
    failures = _failures(run["results"])
    out += ["", f"## Failures ({len([f for f in failures if f.startswith('- ')])})", ""]
    out += failures or ["None."]
    return "\n".join(out) + "\n"


def save(run: dict[str, Any], baseline: dict[str, Any] | None = None) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = RUNS_DIR / f"{run['name']}.json"
    path.write_text(json.dumps(run, ensure_ascii=False, indent=1, default=str), "utf-8")
    path.with_suffix(".md").write_text(to_markdown(run, baseline), "utf-8")
    return path


def load_run(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def errors(results: list[dict[str, Any]]) -> int:
    return sum(1 for r in results if "error" in (r.get("generation") or {}))
