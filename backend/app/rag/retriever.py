"""Hybrid retrieval, as a LangChain retriever.

Two searches over the chunks of `searchable_documents` (current versions, no
duplicates), both restricted by the company and period found in the question:
- semantic: cosine distance between e5 vectors (HNSW index);
- keyword: Postgres full-text search in Portuguese (GIN index), any word.
Their rankings are merged with Reciprocal Rank Fusion: score = sum of
1 / (60 + rank) over both lists. RRF needs no score calibration between the two
searches (cosine and ts_rank live on different scales).

Measured on the real corpus: filters took "right quarter in the top 5" from
0.54 to 1.00; keywords added exact financial terms inside tables (Vale's "Dívida
líquida" table, missed by vectors alone).
"""

from dataclasses import replace
from itertools import zip_longest
from typing import Any

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.embedding.encoder import get_encoder
from app.rag.query import QuestionScope

RRF_K = 60
# Periodic reports define "the latest quarter" (material facts are event dates).
PERIODIC_TYPES = ("Press-release", "Relatório de Análise Gerencial")

_COLUMNS = """c.id AS chunk_id, c.content, c.page_start, c.page_end,
       d.id AS document_id, d.source_id, d.doc_type, d.title, d.reference_date, d.source_url,
       co.name AS company, co.tickers[1] AS ticker"""
_FROM = """FROM chunks c
  JOIN searchable_documents d ON d.id = c.document_id
  JOIN companies co ON co.id = d.company_id
 WHERE c.embedding IS NOT NULL"""
# Any word of the question (plainto_tsquery ANDs them; a question rarely has all).
_TSQUERY = (
    "to_tsquery('portuguese', replace(plainto_tsquery('portuguese', :query)::text, '&', '|'))"
)


def scope_filter(scope: QuestionScope) -> tuple[str, dict[str, Any]]:
    clauses, params = [], {}
    if scope.ticker:
        clauses.append("co.tickers[1] = :ticker")
        params["ticker"] = scope.ticker
    period = scope.period
    if period and period.kind == "quarter":
        clauses.append(
            "EXTRACT(QUARTER FROM d.reference_date) = :quarter "
            "AND EXTRACT(YEAR FROM d.reference_date) = :year"
        )
        params |= {"quarter": period.quarter, "year": period.year}
    elif period and period.kind == "year":
        clauses.append("EXTRACT(YEAR FROM d.reference_date) = :year")
        params["year"] = period.year
    elif period and period.kind == "latest":
        clauses.append(
            "d.reference_date = (SELECT max(x.reference_date) FROM searchable_documents x "
            "WHERE x.company_id = d.company_id AND x.doc_type = ANY(:periodic))"
        )
        params["periodic"] = list(PERIODIC_TYPES)
    return (" AND " + " AND ".join(clauses)) if clauses else "", params


def rrf(*rankings: list[Any], k: int = RRF_K) -> list[Any]:
    scores: dict[int, float] = {}
    rows: dict[int, Any] = {}
    for ranking in rankings:
        for rank, row in enumerate(ranking):
            scores[row.chunk_id] = scores.get(row.chunk_id, 0.0) + 1 / (k + rank + 1)
            rows[row.chunk_id] = row
    return [rows[i] for i in sorted(scores, key=scores.__getitem__, reverse=True)]


def search(
    db: Session, question: str, scope: QuestionScope, *, top_k: int, candidates: int
) -> list[Any]:
    vector = str(get_encoder().embed_queries([question])[0].tolist())
    db.execute(text("SET LOCAL hnsw.ef_search = 200"))  # filters discard many neighbors
    if len(scope.tickers) < 2:
        return _search_scope(db, question, vector, scope, top_k, candidates)

    # A comparison: one search per company, the passages split between them and
    # interleaved. A single unfiltered search lets one company take every slot
    # ("Petrobras ou Vale?" came back with Vale only).
    per_company = -(-top_k // len(scope.tickers))  # ceil
    rankings = [
        _search_scope(
            db, question, vector, replace(scope, ticker=t, tickers=(t,)), per_company, candidates
        )
        for t in scope.tickers
    ]
    interleaved = [row for group in zip_longest(*rankings) for row in group if row is not None]
    return interleaved[:top_k]


def _search_scope(
    db: Session, question: str, vector: str, scope: QuestionScope, top_k: int, candidates: int
) -> list[Any]:
    where, params = scope_filter(scope)
    semantic = db.execute(
        text(
            f"SELECT {_COLUMNS} {_FROM}{where} "
            f"ORDER BY c.embedding <=> CAST(:vector AS vector) LIMIT :n"
        ),
        {**params, "vector": vector, "n": candidates},
    ).all()
    keyword = db.execute(
        text(
            f"SELECT {_COLUMNS} {_FROM}{where} AND c.search_tsv @@ {_TSQUERY} "
            f"ORDER BY ts_rank_cd(c.search_tsv, {_TSQUERY}) DESC LIMIT :n"
        ),
        {**params, "query": question, "n": candidates},
    ).all()
    return rrf(semantic, keyword)[:top_k]


class HybridRetriever(BaseRetriever):
    """LangChain wrapper: each passage becomes a Document with its citation metadata."""

    db: Any  # sqlalchemy Session (pydantic can't validate it)
    scope: QuestionScope
    top_k: int = 8
    candidates: int = 50

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        rows = search(self.db, query, self.scope, top_k=self.top_k, candidates=self.candidates)
        return [
            Document(
                page_content=row.content,
                metadata={
                    "chunk_id": row.chunk_id,
                    "document_id": row.document_id,
                    "source_id": row.source_id,
                    "company": row.company,
                    "ticker": row.ticker,
                    "doc_type": row.doc_type,
                    "title": row.title,
                    "reference_date": row.reference_date,
                    "page_start": row.page_start,
                    "page_end": row.page_end,
                    "source_url": row.source_url,
                },
            )
            for row in rows
        ]
