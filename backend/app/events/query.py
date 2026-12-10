"""Reading the macro events for the agent's evento_macro tool. Pure functions."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from app.events.detect import Kind, pct
from app.events.service import EventReactions, MacroEvents
from app.impact.query import _fold
from app.market.cotahist import BENCHMARK
from app.network.query import label, num

KIND_WORDS = {
    Kind.COPOM: ("copom", "juros", "selic", "banco central"),
    Kind.OIL: ("petroleo", "brent", "oleo"),
    Kind.DOLLAR: ("dolar", "cambio", "ptax"),
    Kind.ORE: ("minerio", "ferro", "dalian"),
    Kind.NEWS: ("noticias", "noticia", "gdelt", "politica", "politico"),
}
KIND_NAMES = {
    Kind.COPOM: "reunião do Copom",
    Kind.OIL: "choque do petróleo",
    Kind.DOLLAR: "choque do dólar",
    Kind.ORE: "choque do minério",
    Kind.NEWS: "pico de notícias",
}
MOST_HIT = 3


def resolve_kind(text: str) -> Kind | None:
    folded = _fold(text)
    return next((k for k, words in KIND_WORDS.items() if any(w in folded for w in words)), None)


def select(
    events: MacroEvents,
    kind: Kind | None,
    period: tuple[date, date] | None,
    limit: int = 4,
) -> list[EventReactions]:
    chosen = [
        e
        for e in events.events
        if (kind is None or e.event.kind is kind)
        and (period is None or period[0] <= e.event.day <= period[1])
    ]
    return chosen[:limit]  # most recent first


@dataclass(frozen=True)
class EventView:
    text: str
    data: dict[str, Any]


def describe(er: EventReactions, code: str | None, events: MacroEvents) -> EventView:
    e = er.event
    shares = [c for c, k in events.market.kinds.items() if k == "stock"]
    measured = {c: r for c, r in er.reactions.items() if c in shares}
    significant = [c for c, r in measured.items() if r.significant]
    hit = sorted(significant, key=lambda c: -abs(measured[c].z))[:MOST_HIT]
    index = er.reactions.get(BENCHMARK)
    asked = er.reactions.get(code) if code else None

    def reaction(c: str) -> str:
        r = er.reactions[c]
        flags = f", avisos: {', '.join(r.flags)}" if r.flags else ""
        sig = "significativo" if r.significant else "não significativo"
        return f"{label(c)} CAR {pct(r.car)} (z {num(r.z)}, {sig}{flags})"

    parts = [
        f"{KIND_NAMES[e.kind]} | {e.title} | em {e.day:%d/%m/%Y}, dia 0 = 1º pregão a partir de "
        f"{e.effective_on:%d/%m/%Y}",
    ]
    if code:
        parts.append(reaction(code) if asked else f"{label(code)}: sem histórico para medir")
    if index and code != BENCHMARK:
        parts.append(reaction(BENCHMARK))
    parts.append(
        f"{len(significant)} de {len(measured)} ações com reação significativa"
        + (f"; mais atingidas: {'; '.join(reaction(c) for c in hit)}" if hit else "")
    )
    if er.overlaps:
        named = {x.event.id: x.event for x in events.events}
        others = [
            f"{named[i].title}, em {named[i].day:%d/%m/%Y}" if i in named else i
            for i in er.overlaps
        ]
        parts.append(f"atenção: outro evento na mesma janela ({'; '.join(others)})")
    data = {
        "id": e.id,
        "kind": e.kind.value,
        "title": e.title,
        "size": e.size,  # lets the interface rewrite the title in English
        "day": e.day,
        "effective_on": e.effective_on,
        "asset": code,
        "reaction": {"car": asked.car, "z": asked.z, "significant": asked.significant}
        if asked
        else None,
        "index": {"car": index.car, "z": index.z, "significant": index.significant}
        if index
        else None,
        "significant": len(significant),
        "measured": len(measured),
        "most_hit": [{"code": c, "car": measured[c].car, "z": measured[c].z} for c in hit],
        "urls": list(e.urls[:3]),
        "overlaps": list(er.overlaps),
    }
    return EventView(" | ".join(parts), data)
