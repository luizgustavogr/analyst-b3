"""Rule-based interpretation of a question: which company, which period, which metrics.

Rules, not the LLM: they cost no Gemini call (the free tier allows 500/day),
are instant and predictable. When a rule finds nothing, the search simply runs
without that filter. Filters matter: on the real corpus, vectors alone put the
right quarter in the top 5 for 54% of the results; with filters, 100%.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from app.cvm.scope import COMPANIES

_ORDINALS = {"primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4}

# Phrases (lowercase, no accents) -> metric names in the `metrics` catalog.
# Longer phrases are checked first, so "lucro bruto" doesn't also count as "lucro".
METRIC_PHRASES: dict[str, tuple[str, ...]] = {
    "divida liquida sem arrendamento": ("divida_liquida_sem_arrendamentos",),
    "divida bruta sem arrendamento": ("divida_bruta_sem_arrendamentos",),
    "divida liquida": ("divida_liquida", "divida_liquida_sem_arrendamentos"),
    "divida bruta": ("divida_bruta", "divida_bruta_sem_arrendamentos"),
    "endividamento": ("divida_liquida", "divida_bruta"),
    "lucro bruto": ("lucro_bruto",),
    "lucro liquido": ("lucro_liquido_controladores", "lucro_liquido"),
    "prejuizo": ("lucro_liquido_controladores", "lucro_liquido"),
    "lucro": ("lucro_liquido_controladores",),
    "receita liquida": ("receita_liquida",),
    "receitas da intermediacao": ("receita_intermediacao_financeira",),
    "intermediacao financeira": (
        "receita_intermediacao_financeira",
        "despesa_intermediacao_financeira",
        "resultado_bruto_intermediacao",
    ),
    "receita": ("receita_liquida", "receita_intermediacao_financeira"),
    "faturamento": ("receita_liquida",),
    "ebit": ("ebit",),
    "resultado financeiro": ("resultado_financeiro",),
    "patrimonio liquido": ("patrimonio_liquido",),
    "ativo total": ("ativo_total",),
    "caixa": ("caixa_e_equivalentes", "caixa_e_aplicacoes"),
}


@dataclass(frozen=True)
class Period:
    kind: str  # "quarter", "year" or "latest"
    year: int | None = None
    quarter: int | None = None

    @property
    def label(self) -> str:
        if self.kind == "quarter":
            return f"{self.quarter}T{self.year % 100:02d}"
        if self.kind == "year":
            return str(self.year)
        return "mais recente"

    def end(self) -> date | None:
        """Last day of the period (quarters end on 31/03, 30/06, 30/09, 31/12)."""
        if self.kind == "quarter":
            return date(self.year, 3 * self.quarter, 31 if self.quarter in (1, 4) else 30)
        if self.kind == "year":
            return date(self.year, 12, 31)
        return None


@dataclass(frozen=True)
class QuestionScope:
    ticker: str | None = None  # first ticker of the company (as in company_metrics)
    period: Period | None = None
    metrics: tuple[str, ...] = field(default=())


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


def _find_company(question: str) -> str | None:
    norm = normalize(question)
    found = []
    for scoped in COMPANIES.values():
        tickers = [t.lower() for t in scoped.tickers]
        hit = any(re.search(rf"\b{t}\b", norm) for t in tickers)
        for alias in scoped.aliases:
            if alias == "vale":
                # "vale" is also a common word ("quanto vale", "vale a pena"):
                # only the capitalized name counts.
                hit = hit or bool(re.search(r"\bVale\b", question))
            else:
                hit = hit or bool(re.search(rf"\b{re.escape(alias)}\b", norm))
        if hit:
            found.append(scoped.tickers[0])
    # One company per question for now; with several, no company filter (a
    # comparison is better served by the unfiltered search than by one side).
    return found[0] if len(found) == 1 else None


def _find_period(question: str) -> Period | None:
    norm = normalize(question)
    if m := re.search(r"\b([1-4])\s*[tq]\s*(\d{4}|\d{2})\b", norm):  # 4T25, 1Q26, 3T2025
        return Period("quarter", 2000 + int(m[2][-2:]), int(m[1]))
    if m := re.search(
        r"\b(primeiro|segundo|terceiro|quarto|[1-4])\s*o?\s+trimestre\s+(?:de\s+)?(\d{4})", norm
    ):
        quarter = _ORDINALS.get(m[1]) or int(m[1])
        return Period("quarter", int(m[2]), quarter)
    if re.search(r"ultimo trimestre|trimestre mais recente|ultimo resultado|mais recente", norm):
        return Period("latest")
    if m := re.search(r"\b(20\d{2})\b", norm):
        return Period("year", int(m[1]))
    return None


def _find_metrics(question: str) -> tuple[str, ...]:
    norm = normalize(question)
    found: list[str] = []
    for phrase in sorted(METRIC_PHRASES, key=len, reverse=True):
        # Whole words (plural allowed): "ebit" must not match "ebitda".
        if re.search(rf"\b{re.escape(phrase)}s?\b", norm):
            for metric in METRIC_PHRASES[phrase]:
                if metric not in found:
                    found.append(metric)
            norm = norm.replace(phrase, " ")  # "lucro bruto" consumed, not "lucro" again
    return tuple(found)


def interpret(question: str) -> QuestionScope:
    return QuestionScope(
        ticker=_find_company(question),
        period=_find_period(question),
        metrics=_find_metrics(question),
    )
