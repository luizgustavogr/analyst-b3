"""run_agent: runs the graph and validates the answer's citations, like /ask."""

import time
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.graph import build_graph, final_answer
from app.agent.tools import SourceRegistry, build_tools
from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.provider import get_provider

log = get_logger(__name__)


class AgentFailed(RuntimeError):
    """The graph ended without a usable answer."""


class Citation(BaseModel):
    id: str
    kind: str  # passage, fact, market, calculation
    data: dict[str, Any]


class ToolCallOut(BaseModel):
    tool: str
    args: dict[str, Any]
    result: str  # first characters, for inspection
    ms: int


MARKET_DISCLAIMER = (
    "Dados de mercado: dados-b3, projeto independente, sem vínculo com a B3 ou a CVM "
    "(fim de dia; fonte: COTAHIST da B3 e arquivos da CVM). Não é recomendação de investimento."
)


class AgentResult(BaseModel):
    question: str
    answer: str
    found: bool
    grounded: bool
    citations: list[Citation]
    tool_calls: list[ToolCallOut]
    llm_calls: int
    llm_ms: list[int]  # duration of each LLM call
    input_tokens: int
    output_tokens: int
    model: str
    elapsed_ms: int
    # Shown with the answer whenever it relies on that kind of source.
    disclaimers: list[str] = []


def run_agent(db: Session, question: str, purpose: str = "agent") -> AgentResult:
    started = time.monotonic()
    settings = get_settings()
    provider = get_provider()
    registry = SourceRegistry()
    graph = build_graph(
        db, provider, build_tools(db, registry), settings.agent_max_llm_calls, registry, purpose
    )
    state = graph.invoke(
        {"messages": [("user", question)], "llm_calls": 0, "input_tokens": 0, "output_tokens": 0}
    )
    final = final_answer(state)
    if final is None:
        raise AgentFailed("the agent ended without calling responder")

    cited = [i for i in dict.fromkeys(final.get("ids") or []) if i in registry.sources]
    invented = set(final.get("ids") or []) - registry.sources.keys()
    if invented:
        log.warning("agent_invented_citations", ids=sorted(invented), question=question)
    found = bool(final.get("encontrou"))
    return AgentResult(
        question=question,
        answer=final.get("resposta", ""),
        found=found,
        grounded=found and bool(cited),
        citations=[
            Citation(id=i, kind=registry.sources[i].kind, data=registry.sources[i].data)
            for i in cited
        ],
        tool_calls=[ToolCallOut(**c) for c in registry.calls],
        llm_calls=state["llm_calls"],
        llm_ms=registry.llm_ms,
        input_tokens=state["input_tokens"],
        output_tokens=state["output_tokens"],
        model=provider.model_name,
        elapsed_ms=int((time.monotonic() - started) * 1000),
        disclaimers=(
            [MARKET_DISCLAIMER] if any(registry.sources[i].kind == "market" for i in cited) else []
        ),
    )
