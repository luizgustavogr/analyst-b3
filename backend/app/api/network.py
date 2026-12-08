"""GET /network: the market as a graph (tree, communities, centrality, correlations).

Read-only, from our own tables (no LLM, no provider call): app/network builds it
from the last year of closes and keeps it in memory until a new session arrives.
"""

import math
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.network import graph
from app.network.service import (
    COVERED,
    MAX_DAILY_MOVE,
    MIN_PRESENCE,
    TOP_SHARES,
    WINDOW_SESSIONS,
    market_network,
)

router = APIRouter(prefix="/network", tags=["network"])

DbSession = Annotated[Session, Depends(get_db)]


class Method(BaseModel):
    window_sessions: int = WINDOW_SESSIONS
    top_shares: int = TOP_SHARES
    min_presence: float = MIN_PRESENCE
    min_overlap: int = graph.MIN_OVERLAP
    max_daily_move: float = MAX_DAILY_MOVE


class NodeOut(BaseModel):
    code: str
    kind: str  # stock, index, macro
    covered: bool  # one of the companies the platform covers
    community: int  # 1 = largest; 0 = alone
    degree: int
    betweenness: float
    x: float
    y: float
    volume: float | None  # R$ traded in the window (shares only)


class EdgeOut(BaseModel):
    a: str
    b: str
    rho: float


class NetworkOut(BaseModel):
    start: date
    end: date
    sessions: int
    modularity: float
    method: Method
    nodes: list[NodeOut]
    edges: list[EdgeOut]  # the minimum spanning tree
    # Full correlation matrix in `codes` order; null where a pair lacks data.
    codes: list[str]
    rho: list[list[float | None]]


@router.get("")
def get_network(db: DbSession) -> NetworkOut:
    result = market_network(db)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "sem um ano de preços para montar a rede")
    net = result.network
    codes = [n.code for n in net.nodes]

    def rho(a: str, b: str) -> float | None:
        if a == b:
            return 1.0
        value = net.correlations[a].get(b)
        return None if value is None or math.isnan(value) else round(value, 3)

    return NetworkOut(
        start=result.start,
        end=result.end,
        sessions=result.sessions,
        modularity=round(net.modularity, 4),
        method=Method(),
        nodes=[
            NodeOut(
                code=n.code,
                kind=result.kinds[n.code],
                covered=n.code in COVERED,
                community=n.community,
                degree=n.degree,
                betweenness=n.betweenness,
                x=n.x,
                y=n.y,
                volume=result.volume.get(n.code),
            )
            for n in net.nodes
        ],
        edges=[EdgeOut(a=e.a, b=e.b, rho=e.rho) for e in net.edges],
        codes=codes,
        rho=[[rho(a, b) for b in codes] for a in codes],
    )
