"""The two interface languages. Answers, figures and labels follow the one the user picked.

The corpus stays in Portuguese (CVM filings): only what is written for the user changes.
Portuguese is the default, so callers that don't say (the eval, older clients) keep it.
"""

from datetime import date
from typing import Literal

Language = Literal["en", "pt"]
DEFAULT_LANGUAGE: Language = "pt"


def format_day(day: date, language: Language) -> str:
    """30/09/2026 in Portuguese, Sep 30, 2026 in English."""
    return f"{day:%b} {day.day}, {day.year}" if language == "en" else f"{day:%d/%m/%Y}"


# The answer's language, as the last rule of both prompts (RAG and agent).
ANSWER_RULE: dict[Language, str] = {
    "pt": "Português do Brasil, no máximo 150 palavras (sem contar os ids).",
    "en": (
        "Responda em inglês (English), no máximo 150 palavras (sem contar os ids). Escreva os "
        'números no padrão do inglês (ex.: "R$15.6 billion", "3Q26"), sem converter a moeda, '
        "e mantenha em português só os nomes próprios de documentos."
    ),
}
