"""The agent's tools. Every result is recorded in a SourceRegistry under an id
(P# passages, F# CVM facts, M# market data, I# price impact, R# market network,
C# calculations): the final answer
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
from app.impact.query import FLAG_TEXT, parse_period, pct, select_events
from app.impact.service import company_impact
from app.impact.study import EVENT_WINDOW
from app.market.provider import MarketDataError
from app.market.service import SCOPED_TICKERS, get_market_data
from app.network import query as network_query
from app.network.service import market_network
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


class ImpactArgs(BaseModel):
    empresa_ou_ticker: str = Field(description="ex.: 'Vale' ou 'VALE3'")
    data: str | None = Field(
        default=None,
        description='dia, mês ou ano do evento: "2026-03-31", "03/2026", "2026"; vazio = recentes',
    )
    assunto: str | None = Field(
        default=None, description='palavras do título, ex.: "bloqueio de recursos", "1T26"'
    )
    apenas_significativos: bool = Field(
        default=False, description="true = só eventos com reação estatisticamente significativa"
    )


class NetworkArgs(BaseModel):
    ativo: str = Field(description="ticker, empresa, 'Ibovespa', 'Brent' ou 'dólar'")
    comparar_com: list[str] | None = Field(
        default=None,
        description="outros ativos para ver a correlação, ex.: ['PRIO3', 'Brent']; "
        "Ibovespa, Brent e dólar já vêm sempre",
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

    def impacto_evento(
        empresa_ou_ticker: str,
        data: str | None = None,
        assunto: str | None = None,
        apenas_significativos: bool = False,
    ) -> str:
        ticker = _quote_ticker(empresa_ou_ticker)
        if ticker is None:
            return f"ERRO: {empresa_ou_ticker!r} não é uma empresa ou ticker coberto"
        period = parse_period(data) if data else None
        if data and period is None:
            return f"ERRO: data {data!r} inválida; use AAAA-MM-DD, MM/AAAA ou AAAA"
        with SessionLocal() as session:
            impact = company_impact(session, ticker)
        if impact is None or impact.prices_through is None:
            return f"ERRO: sem preços de {ticker} para medir o impacto"
        events = select_events(impact.events, period, assunto, apenas_significativos)
        if not events:
            return "Nenhum fato relevante ou divulgação de resultado com esses filtros."
        first, last = EVENT_WINDOW
        # The method note goes last: the trace keeps only a result's first characters.
        method = (
            f"Retorno anormal = retorno da ação (com proventos) menos o esperado pelo modelo de "
            f"mercado contra {impact.benchmark}; CAR soma os pregões [{first:+d}, {last:+d}] em "
            f"torno do dia 0 (1º pregão a partir da entrega à CVM). |z| >= 2 = significativo. "
            f"É associação estatística, não prova de causa. Preços até "
            f"{impact.prices_through:%d/%m/%Y}."
        )
        lines = []
        for e in events:
            docs = "; ".join(f"{d.doc_type}: {d.title or ''}".strip() for d in e.documents)
            s = e.study
            data_out: dict[str, Any] = {
                "ticker": ticker,
                "delivered_on": e.delivered_on,
                "documents": [
                    {"id": d.id, "doc_type": d.doc_type, "title": d.title} for d in e.documents
                ],
                "benchmark": impact.benchmark,
            }
            if s is None:
                iid = registry.add("I", "impact", data_out)
                lines.append(
                    f"[{iid}] {ticker} | entregue em {e.delivered_on:%d/%m/%Y} | {docs} | "
                    "sem histórico de preços suficiente para medir"
                )
                continue
            data_out |= {
                "day_zero": s.day_zero,
                "car": s.car,
                "z": s.z,
                "significant": s.significant,
                "window": [first, last],
                "beta": s.beta,
                "flags": [f.value for f in s.flags],
            }
            iid = registry.add("I", "impact", data_out)
            warnings = "; ".join(FLAG_TEXT[f] for f in s.flags)
            lines.append(
                f"[{iid}] {ticker} | entregue em {e.delivered_on:%d/%m/%Y} (dia 0: "
                f"{s.day_zero:%d/%m/%Y}) | {docs} | CAR {pct(s.car)} | z {s.z:+.2f}"
                + f" | {'significativo' if s.significant else 'não significativo'}"
                + f" | beta {s.beta:.2f}"
                + (f" | avisos: {warnings}" if warnings else "")
            )
        return "\n".join([*lines, method])

    def rede_mercado(ativo: str, comparar_com: list[str] | None = None) -> str:
        with SessionLocal() as session:
            market = market_network(session)
        if market is None:
            return "ERRO: sem um ano de preços para montar a rede do mercado"
        codes = set(market.kinds)
        code = network_query.resolve(ativo, codes)
        if code is None:
            return (
                f"ERRO: {ativo!r} não está na rede (as {len(codes) - 3} ações mais negociadas, "
                "Ibovespa, Brent e dólar)"
            )
        others = [network_query.resolve(c, codes) for c in comparar_com or []]
        missing = [c for c, r in zip(comparar_com or [], others, strict=True) if r is None]
        view = network_query.describe(code, market, [o for o in others if o])
        rid = registry.add("R", "network", view.data)
        note = (
            "Correlação mede o quanto os retornos diários andam juntos (-1 a +1); não é causa. "
            "O Ibovespa contém as próprias ações, o que eleva a correlação delas com ele."
        )
        if missing:
            note += f" Fora da rede: {', '.join(missing)}."
        return f"[{rid}] {view.text}\n{note}"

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
            impacto_evento,
            ImpactArgs,
            "Como o preço da ação reagiu a fatos relevantes e divulgações de resultado: "
            "retorno anormal acumulado (CAR) e teste z, com preços oficiais da B3 (COTAHIST).",
        ),
        tool(
            rede_mercado,
            NetworkArgs,
            "Rede do mercado no último ano: correlação de um ativo com Ibovespa, Brent, dólar "
            "e outras ações, sua comunidade e centralidade. Use para 'anda mais com X ou Y?'.",
        ),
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
