"""CLI: python -m app.eval run | promote (see app/eval/__init__.py)."""

import argparse
import shutil
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.models import LlmCall
from app.db.session import SessionLocal
from app.eval import agent_runner, dataset, report, runner


def _run_settings(layers: tuple[str, ...], use_judge: bool, system: str) -> dict[str, Any]:
    """Everything that changes the scores: two runs are comparable only if it matches."""
    s = get_settings()
    return {
        "system": system,  # "ask" (pipeline) or "agent"
        # Relative dates ("deste ano") resolve against it: a merge on another day
        # would change what some questions mean.
        "today": date.today().isoformat(),
        "layers": list(layers),
        "model": s.gemini_model,
        "judge_model": s.eval_judge_model if use_judge and "generation" in layers else None,
        "config": {
            "rag_top_k": s.rag_top_k,
            "chunk_max_tokens": s.chunk_max_tokens,
            "embedding_onnx_file": s.embedding_onnx_file,
            "agent_max_llm_calls": s.agent_max_llm_calls,
        },
    }


def _finish(run: dict[str, Any]) -> int:
    results = run["results"]
    run["errors"] = report.errors(results)
    run["summary"] = report.summarize(results)
    name = "agent-baseline" if run.get("system") == "agent" else "baseline"
    baseline = report.load_run(report.EVAL_DIR / f"{name}.json")
    path = report.save(run, baseline)
    print(report.to_markdown(run, baseline))
    print(f"saved: {path} (and .md)")
    return 0


def _run(args: argparse.Namespace) -> int:
    agent = args.system == "agent"
    default_path = dataset.AGENT_PATH if agent else dataset.DEFAULT_PATH
    questions = dataset.load(Path(args.questions) if args.questions else default_path)
    # The agent interprets and retrieves by itself: only its answers are scored.
    layers = ("generation",) if agent else tuple(args.layers.split(","))
    use_judge = not args.no_judge and not agent
    settings = _run_settings(layers, use_judge, args.system)

    target = report.load_run(Path(args.into)) if args.into else None
    if args.into:
        if target is None:
            print(f"no run at {args.into}", file=sys.stderr)
            return 1
        current = {k: target.get(k) for k in settings}
        if current != settings:
            # Different model, judge, layers or retrieval settings: merging would mix
            # two systems in one score.
            print(
                f"settings changed since {target['name']}: {current} != {settings}", file=sys.stderr
            )
            return 1
        failed = [r["id"] for r in target["results"] if "error" in (r.get("generation") or {})]
        wanted = set(args.only.split(",")) if args.only else set(failed)
        if not wanted:
            print(f"{target['name']} has no failed questions to re-run")
            return 0
    else:
        wanted = set(args.only.split(",")) if args.only else None
    if wanted is not None:
        questions = [q for q in questions if q.id in wanted]

    started = datetime.now(UTC)
    with SessionLocal() as db:
        try:
            if agent:
                results = agent_runner.run(db, questions)
            else:
                results = runner.run(db, questions, layers, use_judge)
        except runner.BudgetError as exc:
            print(f"not enough quota for a complete run: {exc}", file=sys.stderr)
            return 2
        calls = db.scalar(
            select(func.count())
            .select_from(LlmCall)
            .where(LlmCall.created_at >= started, LlmCall.purpose.like("eval%"))
        )

    if target is not None:
        # Same system, same day: replace those questions' results in the original run.
        fresh = {r["id"]: r for r in results}
        target["results"] = [fresh.get(r["id"], r) for r in target["results"]]
        target["llm_calls"] = target.get("llm_calls", 0) + calls
        target.setdefault("merges", []).append(
            {"at": started.isoformat(timespec="seconds"), "ids": sorted(fresh)}
        )
        return _finish(target)

    return _finish(
        {
            "name": started.strftime("%Y%m%d-%H%M%S"),
            "questions": len(questions),
            **settings,
            "llm_calls": calls,
            "results": results,
        }
    )


def _promote(args: argparse.Namespace) -> int:
    source = Path(args.run)
    run = report.load_run(source.with_suffix(".json"))
    if args.as_.endswith("baseline") and (run is None or run.get("errors")):
        print(
            "a run with failed questions can't be the baseline: it isn't comparable",
            file=sys.stderr,
        )
        return 1
    for suffix in (".json", ".md"):
        shutil.copyfile(source.with_suffix(suffix), report.EVAL_DIR / f"{args.as_}{suffix}")
    print(f"{source.stem} is now eval/{args.as_}.json/.md")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.eval")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the question set")
    run.add_argument("--system", choices=["ask", "agent"], default="ask")
    run.add_argument("--layers", default=",".join(runner.LAYERS))
    run.add_argument("--no-judge", action="store_true")
    run.add_argument("--only", help="comma-separated question ids")
    run.add_argument(
        "--into",
        help="eval/runs/<name>.json: re-run its failed questions (or --only) and merge",
    )
    run.add_argument("--questions", help="question file (default eval/questions.yaml)")
    promote = sub.add_parser("promote", help="keep a run as baseline or latest (committed)")
    promote.add_argument("run", help="eval/runs/<name>.json")
    promote.add_argument(
        "--as",
        dest="as_",
        choices=["baseline", "latest", "agent-baseline", "agent-latest"],
        required=True,
    )
    args = parser.parse_args(argv)
    return _run(args) if args.command == "run" else _promote(args)


if __name__ == "__main__":
    sys.exit(main())
