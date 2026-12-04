"""The agent's tools. Every result is recorded in a SourceRegistry under an id
(P# passages, F# CVM facts, M# market data, C# calculations): the final answer
cites those ids and the service keeps only ids that a tool really returned.

Tools never raise into the agent: a failure comes back as text ("ERRO: ...") so
the model can adapt (try another period, say what's missing).
"""

import json
import threading
import time
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.calculator import CalculatorError, calculate
from app.core.config import get_settings
from app.core.logging import get_logger
from app.cvm.scope import COMPANIES
from app.db.models import Metric
from app.db.session import SessionLocal
from app.market.provider import MarketDataError
from app.market.service import SCOPED_TICKERS, get_market_data
from app.rag.facts import find_facts
from app.rag.query import QuestionScope, interpret
from app.rag.retriever import search

PASSAGES_PER_SEARCH = 5
log = get_logger(__name__)


@dataclass
class Source:
    id: str
    kind: str  # passage, fact, market, calculation
    data: dict[str, Any]


@dataclass
class SourceRegistry:
    sources: dict[str, Source] = field(default_factory=dict)
    calls: list[dict[str, Any]] = field(default_factory=list)  # the trace, for the API
    llm_ms: list[int] = field(default_factory=list)  # duration of each LLM call
    # Parallel tool calls run in threads: numbering and appending must be atomic,
    # or two threads could both hand out "P3".
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, prefix: str, kind: str, data: dict[str, Any]) -> str:
        with self._lock:
            n = sum(1 for s in self.sources.values() if s.kind == kind) + 1
            source_id = f"{prefix}{n}"
            self.sources[source_id] = Source(source_id, kind, data)
            return source_id

    def record_call(self, call: dict[str, Any]) -> None:
        with self._lock:
            self.calls.append(call)


def _resolve_company(text: str | None) -> tuple[str, ...]:
    return interpret(text).tickers if text else ()


def _quote_ticker(text: str) -> str | None:
    """'PETR3' -> PETR3 (the class asked for); 'Petrobras' -> its most traded class."""
    candidate = text.strip().upper()
    if candidate in SCOPED_TICKERS:
        return candidate
    tickers = _resolve_company(text)
    if len(tickers) != 1:
        return None
    return next(c.quote_ticker for c in COMPANIES.values() if c.tickers[0] == tickers[0])


class SearchArgs(BaseModel):
    consulta: str = Field(description="o que procurar, em português")
    empresa: str | None = Field(default=None, description="nome ou ticker; vazio = todas")
    periodo: str | None = Field(
        default=None, description='ex.: "4T25", "2025", "último trimestre"; vazio = qualquer'
    )


class MetricsArgs(BaseModel):
    empresa: str = Field(description="nome ou ticker da empresa")
    metricas: list[str] = Field(
        description="nomes do catálogo, ex.: ['lucro_liquido_controladores']"
    )
    periodo: str | None = Field(
        default=None, description='ex.: "4T25", "2025", "junho de 2026"; vazio = mais recente'
    )


class MarketArgs(BaseModel):
    empresa_ou_ticker: str = Field(description="ex.: 'Petrobras' ou 'PETR3'")
    tipo: Literal["cotacao", "multiplos", "dividendos"] = Field(
        description="cotacao: último fechamento e até 30 pregões; multiplos: P/L, P/VP, "
        "EV/EBITDA; dividendos: dividend yield 12 meses e pagamentos"
    )


class CalcArgs(BaseModel):
    expressao: str = Field(description='só números e + - * / ( ), ex.: "41.81 / 10.89"')


class AnswerArgs(BaseModel):
    encontrou: bool = Field(description="true só se as fontes respondem à pergunta")
    resposta: str = Field(
        description="resposta final em português, com o id da fonte entre colchetes logo "
        'depois de cada número ou afirmação, ex.: "lucro de R$ 1,6 bilhão [F1]"'
    )
    ids: list[str] = Field(description='ids das fontes usadas, ex.: ["F1", "M1", "C1"]')


RESPONDER = "responder"


def build_tools(db: Session, registry: SourceRegistry) -> list[StructuredTool]:
    """`db` is only used here, before the graph runs. Each tool call opens its own
    session: LangGraph runs parallel tool calls in threads, and a SQLAlchemy session
    must never be shared between threads."""
    catalog = db.execute(select(Metric.name, Metric.description).order_by(Metric.name)).all()
    known_metrics = {name for name, _ in catalog}

    def buscar_documentos(
        consulta: str, empresa: str | None = None, periodo: str | None = None
    ) -> str:
        scope = interpret(consulta)
        if empresa:
            tickers = _resolve_company(empresa)
            if not tickers:
                return f"ERRO: empresa {empresa!r} fora da cobertura"
            scope = replace(
                scope, ticker=tickers[0] if len(tickers) == 1 else None, tickers=tickers
            )
        if periodo:
            scope = replace(scope, period=interpret(periodo).period)
        with SessionLocal() as session:  # one session per call: tools may run in parallel
            rows = search(session, consulta, scope, top_k=PASSAGES_PER_SEARCH, candidates=50)
        if not rows:
            return "Nenhum trecho encontrado com esses filtros."
        out = []
        for r in rows:
            pages = (
                str(r.page_start) if r.page_start == r.page_end else f"{r.page_start}-{r.page_end}"
            )
            pid = registry.add(
                "P",
                "passage",
                {
                    "document_id": r.document_id,
                    "source_id": r.source_id,
                    "ticker": r.ticker,
                    "doc_type": r.doc_type,
                    "title": r.title,
                    "reference_date": r.reference_date,
                    "pages": pages,
                    "source_url": r.source_url,
                },
            )
            out.append(
                f"[{pid}] {r.company} ({r.ticker}) | {r.doc_type} | {r.title or ''} | "
                f"{r.reference_date:%d/%m/%Y} | p. {pages}\n{r.content}"
            )
        return "\n\n".join(out)

    def metricas_cvm(empresa: str, metricas: list[str], periodo: str | None = None) -> str:
        tickers = _resolve_company(empresa)
        if len(tickers) != 1:
            return f"ERRO: informe uma empresa coberta (recebi {empresa!r})"
        unknown = [m for m in metricas if m not in known_metrics]
        if unknown:
            return f"ERRO: métricas desconhecidas {unknown}; use nomes do catálogo"
        scope = QuestionScope(
            ticker=tickers[0],
            tickers=tickers,
            period=interpret(periodo).period if periodo else None,
            metrics=tuple(metricas),
        )
        with SessionLocal() as session:
            facts = find_facts(session, scope)
        if not facts:
            return "Nenhum dado da CVM para essa empresa, métrica e período."
        lines = []
        for f in facts:
            fid = registry.add(
                "F",
                "fact",
                {
                    "metric": f.metric,
                    "value": f.value_text,
                    "period": f.period_label,
                    "source": f.source,
                    "derived": f.derived,
                    "ticker": f.ticker,
                },
            )
            lines.append(f.prompt_line().replace(f"[{f.id}]", f"[{fid}]", 1))
        return "\n".join(lines)

    def dados_mercado(empresa_ou_ticker: str, tipo: str) -> str:
        ticker = _quote_ticker(empresa_ou_ticker)
        if ticker is None:
            return f"ERRO: {empresa_ou_ticker!r} não é uma empresa ou ticker coberto"
        try:
            with SessionLocal() as session:
                market = get_market_data(session, tipo, ticker)
        except (MarketDataError, ValueError) as exc:
            return f"ERRO: dados de mercado indisponíveis ({exc})"
        mid = registry.add(
            "M",
            "market",
            {
                "kind": tipo,
                "ticker": ticker,
                "data": market.data,
                "source": market.source,
                "fetched_on": market.fetched_on,
            },
        )
        return (
            f"[{mid}] {ticker} | {tipo} | dados de fim de dia | fonte: {market.source}\n"
            f"{json.dumps(market.data, ensure_ascii=False)}"
        )

    def calculadora(expressao: str) -> str:
        try:
            value = calculate(expressao)
        except CalculatorError as exc:
            return f"ERRO: {exc}"
        cid = registry.add("C", "calculation", {"expression": expressao, "result": value})
        return f"[{cid}] {expressao} = {value:.6g}"

    def responder(encontrou: bool, resposta: str, ids: list[str]) -> str:
        # Only reached when called together with other tools: it answered before
        # seeing their results, so the answer is ignored.
        return "Resposta ignorada: chame responder sozinho, depois de ver os resultados."

    metric_list = "; ".join(f"{name}: {desc.split('.')[0]}" for name, desc in catalog)

    def tool(fn, args, description: str) -> StructuredTool:
        def recorded(**kwargs):
            started = time.monotonic()
            try:
                result = fn(**kwargs)
            except Exception:
                # Each tool turns the failures it expects into "ERRO: ..."; this net
                # catches the rest (a bug, an edge case). One bad tool call must not
                # end the whole question in a 502 after spending its LLM calls: the
                # model reads the error and can try another way. The detail goes to
                # the log, never to the model (it would land in the answer's trace).
                log.exception("agent_tool_failed", tool=fn.__name__)
                result = "ERRO: falha interna nesta ferramenta; tente outra abordagem"
            registry.calls.append(
                {
                    "tool": fn.__name__,
                    "args": kwargs,
                    "result": result[:200],
                    "ms": int((time.monotonic() - started) * 1000),
                }
            )
            return result

        return StructuredTool.from_function(
            func=recorded, name=fn.__name__, args_schema=args, description=description
        )

    market = (
        # dados-b3's free plan is for personal use; "a service built on the data" needs
        # its enterprise plan. MARKET_DATA_ENABLED=false takes the tool out of the agent
        # (e.g. before publishing the project for other people).
        [
            tool(
                dados_mercado,
                MarketArgs,
                "Dados de mercado de fim de dia (fonte: dados-b3, a partir do COTAHIST da B3): "
                "cotação, múltiplos (P/L, P/VP, EV/EBITDA) e dividendos.",
            )
        ]
        if get_settings().market_data_enabled
        else []
    )
    return [
        tool(
            buscar_documentos,
            SearchArgs,
            "Busca trechos de releases, fatos relevantes e relatórios enviados à CVM, com "
            "documento e página. Use para explicações, contexto e números que não estão no "
            "catálogo de métricas.",
        ),
        tool(
            metricas_cvm,
            MetricsArgs,
            "Números exatos das demonstrações financeiras enviadas à CVM (DFP/ITR), por "
            f"empresa e período. Métricas disponíveis: {metric_list}.",
        ),
        *market,
        tool(
            calculadora,
            CalcArgs,
            "Calculadora exata. Use para QUALQUER conta (razões, variações, margens).",
        ),
        tool(
            responder,
            AnswerArgs,
            "Entrega a resposta final. Chame sozinho, quando tiver as fontes necessárias.",
        ),
    ]
