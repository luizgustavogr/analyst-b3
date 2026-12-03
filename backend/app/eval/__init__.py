"""Evaluation harness: a fixed, labeled question set scored layer by layer.

- interpretation: did the rules find the right company, period and metrics?
- retrieval: is a passage with the answer among the ones sent to the LLM?
- generation: right number, right refusal, right citations; open-text answers
  graded by a different model (the judge).

The first two layers cost no LLM quota and can run at will; generation costs one
call per question (+1 judge call per open-text question).

    python -m app.eval run                    # all layers
    python -m app.eval run --layers interpretation,retrieval
    python -m app.eval promote eval/runs/<run>.json --as baseline
"""
