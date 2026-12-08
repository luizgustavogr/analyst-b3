"""Picking events for the agent's impacto_evento tool: period and subject filters.

Pure functions: the tool (app/agent/tools.py) loads the company's events with
app/impact/service.py and narrows them down here.
"""

import re
import unicodedata
from datetime import date, timedelta

from app.impact.service import EventImpact
from app.impact.study import Flag

# A date given as a day matches events this close: the model may pass the
# reference date or a news date instead of the delivery date.
DAY_TOLERANCE = timedelta(days=5)

FLAG_TEXT = {
    Flag.CORPORATE_ACTION: "alta ou queda acima de 20% num pregão (provável desdobramento)",
    Flag.PAYOUTS_NOT_ADJUSTED: "proventos não descontados",
    Flag.PAYOUTS_INCOMPLETE: "histórico de proventos possivelmente incompleto",
    Flag.OVERLAPPING_EVENT: "outro evento da empresa na mesma janela",
    Flag.PARTIAL_WINDOW: "janela ainda em andamento",
}


def _fold(text: str) -> str:
    """Lowercase without accents, for matching."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_period(text: str) -> tuple[date, date] | None:
    """'2026-03-31', '31/03/2026', '03/2026', '2026-03' or '2026' -> date range."""
    text = text.strip()
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text):
        day = date(int(m[1]), int(m[2]), int(m[3]))
        return day - DAY_TOLERANCE, day + DAY_TOLERANCE
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text):
        day = date(int(m[3]), int(m[2]), int(m[1]))
        return day - DAY_TOLERANCE, day + DAY_TOLERANCE
    if m := re.fullmatch(r"(\d{1,2})/(\d{4})|(\d{4})-(\d{2})", text):
        year, month = (int(m[2]), int(m[1])) if m[1] else (int(m[3]), int(m[4]))
        if not 1 <= month <= 12:
            return None
        last = (date(year + month // 12, month % 12 + 1, 1)) - timedelta(days=1)
        return date(year, month, 1), last
    if re.fullmatch(r"\d{4}", text):
        return date(int(text), 1, 1), date(int(text), 12, 31)
    return None


def select_events(
    events: list[EventImpact],
    period: tuple[date, date] | None = None,
    subject: str | None = None,
    only_significant: bool = False,
    limit: int = 6,
) -> list[EventImpact]:
    """The events that pass every filter given, newest first."""
    words = [w for w in re.findall(r"\w+", _fold(subject or "")) if len(w) >= 4]
    picked = []
    for e in events:
        if period and not period[0] <= e.delivered_on <= period[1]:
            continue
        if words:
            titles = _fold(" ".join(f"{d.doc_type} {d.title or ''}" for d in e.documents))
            if not any(w in titles for w in words):
                continue
        if only_significant and not (e.study and e.study.significant):
            continue
        picked.append(e)
    return picked[:limit]


def pct(value: float) -> str:
    return f"{value * 100:+.2f}%".replace(".", ",")
