"""Deterministic evaluation checks: a bug here would silently bias every score."""

from decimal import Decimal

import pytest

from app.eval import live, report
from app.eval.dataset import EvalQuestion, ExpectedSource
from app.eval.metrics import first_hit_rank, number_present, numbers_in


def test_brazilian_numbers_are_parsed():
    text = "Lucro de R$ 15,56 bilhões; carteira de R$ 1.522,4 bilhões; margem de 21,6%; -21,05."

    assert numbers_in(text) == [
        Decimal("15.56"),
        Decimal("1522.4"),
        Decimal("21.6"),
        Decimal("-21.05"),
    ]


def test_quarter_labels_and_tickers_are_not_numbers():
    assert numbers_in("No 4T25, PETR4 subiu") == [Decimal("4")]  # "25" after "T" ignored


@pytest.mark.parametrize(
    "expected, answer, present",
    [
        ("15,56", "lucro de R$ 15,56 bilhões", True),
        ("15,56", "lucro de R$ 15,6 bilhões", True),  # same value, rounded by the answer
        ("15,56", "lucro de R$ 15,563 bilhões", True),  # more precise answer
        ("15,56", "lucro de R$ 16,2 bilhões", False),
        ("1.522,4", "R$ 1.522,4 bilhões", True),
        ("21,6", "margem de 21,6%", True),
        ("-21,05", "prejuízo de R$ -21,05 bilhões", True),
        # Consolidated vs attributable profit: 0.4% apart, different numbers.
        ("110,13", "R$ 110,60 bilhões", False),
        ("4,35", "No 4T25 o lucro subiu", False),  # the "4" of 4T25 isn't 4,35
    ],
)
def test_number_present(expected, answer, present):
    assert number_present(expected, answer) is present


def test_first_hit_rank_needs_same_filing_and_overlapping_pages():
    expected = [ExpectedSource(source_id="1044946", pages=[6, 7])]
    results = [
        ("1044946", 1, 2),  # right filing, wrong pages
        ("999", 6, 6),  # right page, wrong filing
        ("1044946", 7, 8),  # overlap on page 7
    ]

    assert first_hit_rank(results, expected) == 3
    assert first_hit_rank(results[:2], expected) is None


def test_judged_question_requires_a_reference():
    with pytest.raises(ValueError, match="reference"):
        EvalQuestion(id="x", question="por quê?", category="text", judge=True)


def test_summary_scores_each_layer():
    results = [
        {
            "answerable": True,
            "interpretation": {"ticker_ok": True, "period_ok": False, "metrics_ok": True},
            "retrieval": {"rank": 2, "hit_at_3": True, "hit_at_k": True},
            "generation": {"score": 1.0, "found": True, "grounded": True, "citation_ok": True},
        },
        {
            "answerable": False,
            "interpretation": {"ticker_ok": True, "period_ok": True, "metrics_ok": True},
            "retrieval": None,
            "generation": {"score": 0.0, "found": True, "grounded": True, "refusal_ok": False},
        },
    ]

    s = report.summarize(results)

    assert s["interpretation.period"] == 0.5
    assert s["retrieval.mrr"] == 0.5
    assert s["generation.score"] == 0.5
    assert s["generation.refusal"] == 0.0  # answered when it should have refused
    assert s["generation.false_refusal"] == 0.0


def test_failed_questions_are_not_scored():
    ok = {"answerable": True, "generation": {"score": 1.0, "found": True, "grounded": True}}
    failed = {"answerable": True, "generation": {"error": "answer: 503 high demand"}}

    assert report.summarize([ok, failed])["generation.score"] == 1.0  # not 0.5
    assert report.errors([ok, failed]) == 1


def test_incomplete_run_cannot_become_the_baseline(tmp_path, capsys):
    import json

    from app.eval.__main__ import main

    run = tmp_path / "run.json"
    run.write_text(json.dumps({"errors": 1}))

    assert main(["promote", str(run), "--as", "baseline"]) == 1
    assert "can't be the baseline" in capsys.readouterr().err


def test_merging_into_a_run_with_other_settings_is_refused(tmp_path, capsys):
    import json

    from app.eval.__main__ import main

    run = tmp_path / "run.json"
    run.write_text(json.dumps({"name": "old", "model": "another-model", "results": []}))

    assert main(["run", "--into", str(run)]) == 1
    assert "settings changed" in capsys.readouterr().err


def test_agent_question_set_loads_and_requires_citation_kinds():
    from app.eval import dataset

    questions = dataset.load(dataset.AGENT_PATH)

    assert len(questions) == 26
    answerable = [q for q in questions if q.answerable]
    assert all(q.cites for q in answerable)  # every answer must say which tool it used
    assert all(q.numbers or q.market_numbers or q.live for q in answerable)


def test_summary_reports_agent_cost():
    results = [
        {
            "answerable": True,
            "generation": {
                "score": 1.0,
                "found": True,
                "grounded": True,
                "llm_calls": 2,
                "elapsed_ms": 3000,
            },
        },
        {
            "answerable": True,
            "generation": {
                "score": 1.0,
                "found": True,
                "grounded": True,
                "llm_calls": 4,
                "elapsed_ms": 9000,
            },
        },
    ]

    s = report.summarize(results)

    assert (s["agent.llm_calls_mean"], s["agent.llm_calls_max"]) == (3.0, 4.0)
    assert s["agent.latency_median_s"] == 9.0


@pytest.mark.parametrize(
    ("token", "answer", "found"),
    [
        ("12,6", "a PETR4 subiu 12,6% além da média", True),
        ("12,6", "CAR de +12,64%", True),
        ("8,6", "queda de −8,6% no dia", True),  # unicode minus: compared without sign
        ("0,23", "correlação direta de -0,23", True),
        ("0,44", "elo mais fraco +0,45", False),
        ("BOVA11|Ibovespa|IBOV", "passa pelo Ibovespa até o Itaú", True),
        ("SUZB3", "o dólar chega à WEG pela suzb3", True),
        ("UGPA3", "Brent → PRIO3 → PETR4 → ITUB4", False),
    ],
)
def test_live_tokens_are_numbers_without_sign_or_names(token, answer, found):
    assert live.present(token, answer) is found


def test_live_labels_validate_their_kind():
    q = EvalQuestion.model_validate(
        {
            "id": "x",
            "question": "?",
            "category": "fact",
            "live": [{"kind": "macro_car", "a": "ITUB4", "event": "latest:copom"}],
        }
    )
    assert q.live[0].event == "latest:copom"
    with pytest.raises(ValueError):
        EvalQuestion.model_validate(
            {"id": "x", "question": "?", "category": "fact", "live": [{"kind": "beta", "a": "X"}]}
        )
