"""Labels resolved at evaluation time from the tables the agent's tools read (see
dataset.LiveLabel): the market network, the macro events and the filings' impact.

A label resolves to tokens that must all appear in the answer: numbers in Brazilian
format at the tool's own precision, or tickers ("BOVA11|Ibovespa": any name counts).
Numbers are compared without sign (the answer says "queda de 8,6%" as often as "−8,6%").
"""

from datetime import date

from sqlalchemy.orm import Session

from app.eval import metrics
from app.eval.dataset import LiveLabel
from app.events.service import macro_events
from app.impact.service import company_impact
from app.network.graph import tree_path
from app.network.service import market_network

# How an answer may name the codes that are not tickers.
NAMES = {
    "BOVA11": "BOVA11|Ibovespa|IBOV",
    "BRENT": "BRENT|Brent|petróleo",
    "USDBRL": "USDBRL|dólar|PTAX",
    "IRONORE": "IRONORE|minério",
}


def _number(value: float, digits: int) -> str:
    return f"{abs(value):.{digits}f}".replace(".", ",")


def _event(events, ref: str):
    if ref.startswith("latest:"):
        kind = ref.removeprefix("latest:")
        return next((er for er in events.events if er.event.kind.value == kind), None)
    return next((er for er in events.events if er.event.id == ref), None)


def resolve(db: Session, label: LiveLabel) -> list[str] | None:
    """The tokens the answer must contain, or None if the data isn't there today."""
    if label.kind in ("rho", "peer", "path"):
        market = market_network(db)
        if market is None:
            return None
        rho = market.network.correlations.get(label.a, {})
        if label.kind == "rho":
            value = rho.get(label.b or "")
            return None if value is None else [_number(value, 2)]
        if label.kind == "peer":
            shares = [c for c, k in market.kinds.items() if k == "stock" and c != label.a]
            best = max(shares, key=lambda c: rho.get(c, -2.0))
            return [NAMES.get(best, best), _number(rho[best], 2)]
        hops = tree_path(market.network, label.a, label.b or "")
        if not hops:
            return None
        inner = [NAMES.get(h.b, h.b) for h in hops[:-1]]  # the ends are in the question
        return [*inner, _number(min(h.rho for h in hops), 2)]

    if label.kind in ("macro_car", "macro_significant"):
        events = macro_events(db)
        er = events and _event(events, label.event or "")
        if not er:
            return None
        if label.kind == "macro_significant":
            shares = {c for c, k in events.market.kinds.items() if k == "stock"}
            count = sum(1 for c, r in er.reactions.items() if c in shares and r.significant)
            return [str(count)]
        reaction = er.reactions.get(label.a)
        return None if reaction is None else [_number(reaction.car * 100, 1)]

    impact = company_impact(db, label.a)
    if impact is None:
        return None
    studied = [e for e in impact.events if e.study is not None]
    if label.event == "latest":
        event = studied[0] if studied else None
    else:
        day = date.fromisoformat(label.event or "")
        event = next((e for e in studied if e.delivered_on == day), None)
    return None if event is None else [_number(event.study.car * 100, 2)]


def present(token: str, answer: str) -> bool:
    if not token[0].isdigit():
        return any(name.upper() in answer.upper() for name in token.split("|"))
    unsigned = answer.replace("−", " ").replace("-", " ").replace("+", " ")
    return metrics.number_present(token, unsigned)
