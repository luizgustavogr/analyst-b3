"""Answers follow the interface language: prompts, fixed texts and disclaimers."""

from datetime import date

import pytest

from app.agent.graph import SYSTEM as AGENT_SYSTEM
from app.agent.service import DISCLAIMERS
from app.api.ask import AskRequest
from app.core.language import ANSWER_RULE, format_day
from app.rag.chain import NOT_FOUND, prompt


@pytest.mark.parametrize("language", ["pt", "en"])
def test_rag_prompt_asks_for_the_language_and_its_not_found(language):
    system = prompt(language).messages[0].prompt.template
    assert ANSWER_RULE[language] in system
    assert NOT_FOUND[language] in system


def test_agent_prompt_takes_the_language_rule():
    assert ANSWER_RULE["en"] in AGENT_SYSTEM.format(answer_rule=ANSWER_RULE["en"])


def test_every_disclaimer_exists_in_both_languages():
    assert DISCLAIMERS["pt"].keys() == DISCLAIMERS["en"].keys()


def test_requests_default_to_portuguese():
    assert AskRequest(question="lucro da Vale").language == "pt"
    assert AskRequest(question="Vale profit", language="en").language == "en"
    with pytest.raises(ValueError):
        AskRequest(question="Vale profit", language="es")


def test_days_by_language():
    assert format_day(date(2026, 9, 30), "pt") == "30/09/2026"
    assert format_day(date(2026, 9, 3), "en") == "Sep 3, 2026"
