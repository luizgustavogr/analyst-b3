"""run_agent: runs the graph and validates the answer's citations, like /ask."""

import time
from collections.abc import Iterator
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.graph import build_graph, final_answer
from app.agent.tools import SourceRegistry, build_tools
from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.provider import get_provider
from app.rag.citations import inline_ids, reconcile

log = get_logger(__name__)


class AgentFailed(RuntimeError):
    """The graph ended without a usable answer."""


class Citation(BaseModel):
    id: str
    kind: str  # passage, fact, market, impact, network, path, macro, calculation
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


IMPACT_DISCLAIMER = (
    "Reação do preço: retorno anormal estimado pelo modelo de mercado (BOVA11), com preços "
    "do COTAHIST da B3. Associação estatística, não prova de causa. Não é recomendação de "
    "investimento."
)


NETWORK_DISCLAIMER = (
    "Rede do mercado: correlação dos retornos diários do último ano (preços do COTAHIST da B3, "
    "Brent da EIA, dólar PTAX do Banco Central, minério de ferro da bolsa de Dalian). "
    "Associação, não causa. Não é recomendação de investimento."
)
EVENTS_DISCLAIMER = (
    "Eventos macro: reuniões do Copom (Banco Central), choques do Brent (EIA), do dólar (PTAX) "
    "e do minério (Dalian) e picos de notícias sobre o Brasil (GDELT); reação medida pelo "
    "retorno além da média do próprio ativo. Associação, não causa. Não é recomendação de "
    "investimento."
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


def agent_events(db: Session, question: str, purpose: str = "agent") -> Iterator[dict[str, Any]]:
    """The agent's run as events, as they happen (for /agent/stream):

    - step: the model decided to call a tool (tool, args)
    - tool_result: that tool returned (tool, summary)
    - answering: the model is writing the final answer
    - answer: the complete AgentResult, the same /agent returns

    run_agent consumes these same events, so streaming and non-streaming can't diverge.
    """
    started = time.monotonic()
    settings = get_settings()
    provider = get_provider()
    registry = SourceRegistry()
    graph = build_graph(
        db, provider, build_tools(db, registry), settings.agent_max_llm_calls, registry, purpose
    )
    initial = {
        "messages": [("user", question)],
        "llm_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }
    state: dict[str, Any] = initial
    for mode, chunk in graph.stream(initial, stream_mode=["updates", "values"]):
        if mode == "values":
            state = chunk
            continue
        if "agent" in chunk:
            message = chunk["agent"]["messages"][-1]
            calls = message.tool_calls or []
            if len(calls) == 1 and calls[0]["name"] == "responder":
                yield {"type": "answering"}
            for c in calls:
                if c["name"] != "responder":
                    yield {"type": "step", "tool": c["name"], "args": c["args"]}
        if "tools" in chunk:
            for message in chunk["tools"]["messages"]:
                if message.name != "responder":
                    content = str(message.content)
                    yield {"type": "tool_result", "tool": message.name, "summary": content[:160]}

    final = final_answer(state)
    if final is None:
        raise AgentFailed("the agent ended without calling responder")
    result = _result(question, final, state, registry, provider.model_name, started)
    yield {"type": "answer", "result": result}


def run_agent(db: Session, question: str, purpose: str = "agent") -> AgentResult:
    result = None
    for event in agent_events(db, question, purpose):
        if event["type"] == "answer":
            result = event["result"]
    if result is None:
        raise AgentFailed("the agent produced no answer")
    return result


def _result(
    question: str,
    final: dict[str, Any],
    state: dict[str, Any],
    registry: SourceRegistry,
    model: str,
    started: float,
) -> AgentResult:
    listed = final.get("ids") or []
    text = final.get("resposta", "")
    answer, cited = reconcile(text, listed, registry.sources.keys())
    invented = set(listed + inline_ids(text)) - registry.sources.keys()
    if invented:
        log.warning("agent_invented_citations", ids=sorted(invented), question=question)
    found = bool(final.get("encontrou"))
    return AgentResult(
        question=question,
        answer=answer,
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
        model=model,
        elapsed_ms=int((time.monotonic() - started) * 1000),
        disclaimers=[
            text
            for kinds, text in (
                (("market",), MARKET_DISCLAIMER),
                (("impact",), IMPACT_DISCLAIMER),
                (("network", "path"), NETWORK_DISCLAIMER),  # a path is read from the network
                (("macro",), EVENTS_DISCLAIMER),
            )
            if any(registry.sources[i].kind in kinds for i in cited)
        ],
    )
