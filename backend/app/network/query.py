"""Reading the market network for the agent's rede_mercado tool. Pure functions."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from app.cvm.scope import COMPANIES
from app.market.cotahist import BENCHMARK
from app.market.macro import BRENT, USDBRL
from app.network.service import MarketNetwork

LABELS = {BENCHMARK: "Ibovespa (BOVA11)", BRENT: "Brent", USDBRL: "dólar (PTAX)"}
REFERENCES = (BENCHMARK, BRENT, USDBRL)  # always reported, the usual comparisons
PEERS = 5

_ALIASES = {
    BRENT: ("brent", "petroleo", "oleo"),
    USDBRL: ("dolar", "usd", "cambio", "usdbrl", "ptax"),
    BENCHMARK: ("ibovespa", "ibov", "bova11", "indice", "mercado"),
}


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).strip()


def resolve(text: str, codes: set[str]) -> str | None:
    """'Brent', 'dólar', 'Ibovespa', a company name or any ticker in the network."""
    folded = _fold(text)
    candidate = text.strip().upper()
    if candidate in codes:
        return candidate
    for code, words in _ALIASES.items():
        if folded in words:
            return code
    for company in COMPANIES.values():
        if folded in company.aliases or candidate in company.tickers:
            return company.quote_ticker
    # A ticker of another class of a company in the network (PETR3 -> PETR4).
    if re.fullmatch(r"[A-Z]{4}\d{1,2}", candidate):
        return next((c for c in codes if c[:4] == candidate[:4]), None)
    return None


def label(code: str) -> str:
    return LABELS.get(code, code)


def num(value: float, digits: int = 2) -> str:
    return f"{value:+.{digits}f}".replace(".", ",")


@dataclass(frozen=True)
class AssetView:
    code: str
    text: str  # what the model reads
    data: dict[str, Any]  # what the citation card shows


def describe(code: str, market: MarketNetwork, compare: list[str] | None = None) -> AssetView:
    net = market.network
    node = next(n for n in net.nodes if n.code == code)
    rho = net.correlations[code]
    wanted = [c for c in (*REFERENCES, *(compare or [])) if c != code]
    asked = {c: rho.get(c) for c in dict.fromkeys(wanted)}
    peers = sorted(((c, r) for c, r in rho.items() if c not in REFERENCES), key=lambda cr: -cr[1])[
        :PEERS
    ]
    members = sorted(n.code for n in net.nodes if node.community and n.community == node.community)
    links = sorted(e.b if e.a == code else e.a for e in net.edges if code in (e.a, e.b))
    rank = 1 + sum(1 for n in net.nodes if n.betweenness > node.betweenness)

    def pairs(items) -> str:
        return "; ".join(
            f"{label(c)} {num(r) if r is not None else 'sem dados suficientes'}" for c, r in items
        )

    text = (
        f"{label(code)} | correlação dos retornos diários de {market.start:%d/%m/%Y} a "
        f"{market.end:%d/%m/%Y} ({market.sessions} pregões) | com {pairs(asked.items())} | "
        f"mais correlacionados: {pairs(peers)} | "
        + (
            f"comunidade {node.community}: {', '.join(m for m in members if m != code)}"
            if node.community
            else "sem comunidade (isolado)"
        )
        + f" | ligações na árvore (MST): {', '.join(links) or 'nenhuma'}"
        f" | centralidade: grau {node.degree}, intermediação {num(node.betweenness, 2)[1:]} "
        f"({rank}º de {len(net.nodes)})"
    )
    return AssetView(
        code=code,
        text=text,
        data={
            "code": code,
            "label": label(code),
            "start": market.start,
            "end": market.end,
            "sessions": market.sessions,
            "correlations": [{"code": c, "label": label(c), "rho": r} for c, r in asked.items()],
            "peers": [{"code": c, "rho": r} for c, r in peers],
            "community": node.community,
            "community_members": [m for m in members if m != code],
            "tree_links": links,
            "degree": node.degree,
            "betweenness": node.betweenness,
            "betweenness_rank": rank,
            "nodes": len(net.nodes),
        },
    )
