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

from app.core.language import DEFAULT_LANGUAGE, Language
from app.cvm.scope import COMPANIES

# Questions come in Portuguese or English; the rules read both.
_ORDINALS = {
    "primeiro": 1,
    "segundo": 2,
    "terceiro": 3,
    "quarto": 4,
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "1st": 1,
    "2nd": 2,
    "3rd": 3,
    "4th": 4,
}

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
    # English
    "net debt": ("divida_liquida", "divida_liquida_sem_arrendamentos"),
    "gross debt": ("divida_bruta", "divida_bruta_sem_arrendamentos"),
    "debt": ("divida_liquida", "divida_bruta"),
    "gross profit": ("lucro_bruto",),
    "net income": ("lucro_liquido_controladores", "lucro_liquido"),
    "net profit": ("lucro_liquido_controladores", "lucro_liquido"),
    "net loss": ("lucro_liquido_controladores", "lucro_liquido"),
    "earnings": ("lucro_liquido_controladores",),
    "profit": ("lucro_liquido_controladores",),
    "net revenue": ("receita_liquida",),
    "net sales": ("receita_liquida",),
    "financial intermediation": (
        "receita_intermediacao_financeira",
        "despesa_intermediacao_financeira",
        "resultado_bruto_intermediacao",
    ),
    "revenue": ("receita_liquida", "receita_intermediacao_financeira"),
    "sales": ("receita_liquida",),
    "financial result": ("resultado_financeiro",),
    "shareholders equity": ("patrimonio_liquido",),
    "equity": ("patrimonio_liquido",),
    "total assets": ("ativo_total",),
    "cash": ("caixa_e_equivalentes", "caixa_e_aplicacoes"),
}


@dataclass(frozen=True)
class Period:
    kind: str  # "quarter", "year" or "latest"
    year: int | None = None
    quarter: int | None = None

    @property
    def label(self) -> str:
        return self.label_in(DEFAULT_LANGUAGE)

    def label_in(self, language: Language) -> str:
        """4T25 / 2025 / mais recente; 4Q25 / 2025 / latest in English."""
        if self.kind == "quarter":
            return f"{self.quarter}{'Q' if language == 'en' else 'T'}{self.year % 100:02d}"
        if self.kind == "year":
            return str(self.year)
        return "latest" if language == "en" else "mais recente"

    def end(self) -> date | None:
        """Last day of the period (quarters end on 31/03, 30/06, 30/09, 31/12)."""
        if self.kind == "quarter":
            return date(self.year, 3 * self.quarter, 31 if self.quarter in (1, 4) else 30)
        if self.kind == "year":
            return date(self.year, 12, 31)
        return None


@dataclass(frozen=True)
class QuestionScope:
    # The one company asked about (first ticker, as in company_metrics); None when
    # the question names none or several.
    ticker: str | None = None
    period: Period | None = None
    metrics: tuple[str, ...] = field(default=())
    # Every company named, in the order they appear. Two or more = a comparison:
    # each company is searched separately (see app/rag/retriever.py).
    tickers: tuple[str, ...] = field(default=())


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


def _find_companies(question: str) -> tuple[str, ...]:
    norm = normalize(question)
    found: dict[str, int] = {}  # ticker -> position of its first mention
    for scoped in COMPANIES.values():
        patterns = [(rf"\b{t.lower()}\b", norm) for t in scoped.tickers]
        for alias in scoped.aliases:
            if alias == "vale":
                # "vale" is also a common word ("quanto vale", "vale a pena"):
                # only the capitalized name counts.
                patterns.append((r"\bVale\b", question))
            else:
                patterns.append((rf"\b{re.escape(alias)}\b", norm))
        positions = [m.start() for p, text in patterns if (m := re.search(p, text))]
        if positions:
            found[scoped.tickers[0]] = min(positions)
    return tuple(sorted(found, key=found.__getitem__))


_MONTHS = {
    "janeiro": 1,
    "fevereiro": 2,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}
_MONTHS_EN = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
_MONTH_ABBREVIATIONS = {
    name[:3]: number for name, number in (*_MONTHS.items(), *_MONTHS_EN.items())
}
# Relative years, resolved against today's date ("deste ano" = the current year).
_RELATIVE_YEARS = {
    "deste ano": 0,
    "este ano": 0,
    "neste ano": 0,
    "do ano corrente": 0,
    "do ano passado": -1,
    "ano passado": -1,
    "do ano anterior": -1,
    "this year": 0,
    "current year": 0,
    "last year": -1,
    "previous year": -1,
    "prior year": -1,
}
_YEAR = r"(\d{4}|" + "|".join(sorted(_RELATIVE_YEARS, key=len, reverse=True)) + ")"


def _year(text: str, today: date) -> int:
    return today.year + _RELATIVE_YEARS[text] if text in _RELATIVE_YEARS else int(text)


def _quarter_of(month: int) -> int:
    return (month - 1) // 3 + 1


def _find_period(question: str, today: date) -> Period | None:
    norm = normalize(question)
    if m := re.search(r"\b([1-4])\s*[tq]\s*(\d{4}|\d{2})\b", norm):  # 4T25, 1Q26, 3T2025
        return Period("quarter", 2000 + int(m[2][-2:]), int(m[1]))
    if m := re.search(r"\bq([1-4])\s*(?:of\s+)?(\d{4}|\d{2})\b", norm):  # Q3 2026, Q3'26
        return Period("quarter", 2000 + int(m[2][-2:]), int(m[1]))
    if m := re.search(
        rf"\b(primeiro|segundo|terceiro|quarto|[1-4])\s*o?\s+trimestre\s+(?:de\s+)?{_YEAR}", norm
    ):
        quarter = _ORDINALS.get(m[1]) or int(m[1])
        return Period("quarter", _year(m[2], today), quarter)
    if m := re.search(
        rf"\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+quarter\s+(?:of\s+)?{_YEAR}", norm
    ):
        return Period("quarter", _year(m[2], today), _ORDINALS[m[1]])
    # A month means the quarter that contains it ("junho de 2026" = 2T26); for balance
    # sheet items that is the position at the end of the quarter.
    months = "|".join(_MONTHS)
    if m := re.search(rf"\b({months})\s+(?:de\s+)?{_YEAR}", norm):
        return Period("quarter", _year(m[2], today), _quarter_of(_MONTHS[m[1]]))
    months_en = "|".join(_MONTHS_EN)
    if m := re.search(rf"\b({months_en}),?\s+(?:of\s+)?{_YEAR}", norm):  # June 2026
        return Period("quarter", _year(m[2], today), _quarter_of(_MONTHS_EN[m[1]]))
    abbreviations = "|".join(_MONTH_ABBREVIATIONS)
    if m := re.search(rf"\b({abbreviations})/(\d{{2}}|\d{{4}})\b", norm):  # jun/26
        return Period("quarter", 2000 + int(m[2][-2:]), _quarter_of(_MONTH_ABBREVIATIONS[m[1]]))
    if re.search(
        r"ultimo trimestre|trimestre mais recente|ultimo resultado|mais recente"
        r"|(?:last|latest|most recent) (?:quarter|results?)|\bmost recent\b",
        norm,
    ):
        return Period("latest")
    if m := re.search(rf"\b{_YEAR}\b", norm):
        if m[1] in _RELATIVE_YEARS or m[1].startswith("20"):
            return Period("year", _year(m[1], today))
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


def interpret(question: str, today: date | None = None) -> QuestionScope:
    """`today` resolves relative years ("deste ano"); defaults to the real date."""
    companies = _find_companies(question)
    return QuestionScope(
        ticker=companies[0] if len(companies) == 1 else None,
        period=_find_period(question, today or date.today()),
        metrics=_find_metrics(question),
        tickers=companies,
    )
