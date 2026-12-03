"""The labeled question set (eval/questions.yaml) and its schema."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "eval" / "questions.yaml"


class ExpectedSource(BaseModel):
    """A passage that answers the question: CVM's filing id (stable across rebuilds)
    and the pages where the answer is."""

    source_id: str
    pages: list[int]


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
