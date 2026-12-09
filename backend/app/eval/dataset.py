"""The labeled question set (eval/questions.yaml) and its schema."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

EVAL_DIR = Path(__file__).resolve().parents[2] / "eval"
DEFAULT_PATH = EVAL_DIR / "questions.yaml"
AGENT_PATH = EVAL_DIR / "agent_questions.yaml"


class ExpectedSource(BaseModel):
    """A passage that answers the question: CVM's filing id (stable across rebuilds)
    and the pages where the answer is."""

    source_id: str
    pages: list[int]


class MarketNumber(BaseModel):
    """A market figure resolved at evaluation time from the day's cache (prices change
    daily, so the label is "the value the source gives today", not a fixed number)."""

    ticker: str
    tipo: Literal["cotacao", "multiplos", "dividendos"]
    field: str  # key in the trimmed data, e.g. "pl_12m"


class LiveLabel(BaseModel):
    """A figure of our own tables resolved at evaluation time: the market network and the
    event studies move with every session, so the label is "what the tool gives today".

    rho: correlation of a and b. peer: a's most correlated share (its ticker and rho).
    path: every asset on the tree path from a to b, and the weakest link's rho.
    macro_car: a's reaction (CAR, %) to a macro event; event is an id ("oil-2026-10-02")
    or "latest:<kind>" ("latest:copom"). macro_significant: how many shares reacted
    significantly to the event. impact_car: a's reaction (CAR, %) to its filing delivered
    on event (YYYY-MM-DD) or "latest".
    """

    kind: Literal["rho", "peer", "path", "macro_car", "macro_significant", "impact_car"]
    a: str
    b: str | None = None
    event: str | None = None


class ExpectedInterpretation(BaseModel):
    ticker: str | None = None
    period: str | None = None  # as Period.label: "4T25", "2025", "mais recente"
    metrics: list[str] = Field(default_factory=list)  # must be among those detected


class EvalQuestion(BaseModel):
    id: str
    question: str
    category: Literal["fact", "text", "period", "refusal", "tricky"]
    # False: the system must say it didn't find it (out of scope, data we don't have).
    answerable: bool = True
    expect: ExpectedInterpretation = Field(default_factory=ExpectedInterpretation)
    # Numbers that must appear in the answer, Brazilian format, at the answer's precision.
    # "15,56|15.563": alternative forms of the same number (any of them counts).
    numbers: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)  # metrics that should be cited
    sources: list[ExpectedSource] = Field(default_factory=list)
    # Open-text questions: graded by the judge against this reference.
    judge: bool = False
    reference: str | None = None
    key_points: list[str] = Field(default_factory=list)
    note: str | None = None  # why the question is in the set
    # Agent set only: market figures checked against today's data, and the kinds of
    # source the answer must cite (e.g. ["fact", "calculation"] for a margin).
    market_numbers: list[MarketNumber] = Field(default_factory=list)
    cites: list[str] = Field(default_factory=list)
    live: list[LiveLabel] = Field(default_factory=list)

    @model_validator(mode="after")
    def judged_questions_have_a_reference(self) -> "EvalQuestion":
        if self.judge and not self.reference:
            raise ValueError(f"{self.id}: judged questions need a reference answer")
        return self


def load(path: Path = DEFAULT_PATH) -> list[EvalQuestion]:
    questions = [EvalQuestion.model_validate(q) for q in yaml.safe_load(path.read_text("utf-8"))]
    ids = [q.id for q in questions]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"duplicate question ids: {sorted(duplicates)}")
    return questions
