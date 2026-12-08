"""What is collected: which companies and which kinds of filing.

Kept in code (not in the database) because changing the scope is a product
decision that should go through review, like any other change.
"""

from dataclasses import dataclass

from app.db.models import StatementLayout


@dataclass(frozen=True)
class ScopedCompany:
    # CVM's registry has no tickers, so they live here.
    tickers: list[str]
    # Which chart of accounts the company files with. Banks use a different one:
    # the same account code can mean different things (e.g. 2.03 is equity for an
    # industrial company and financial liabilities for a bank). Declared, not
    # guessed, so adding a company makes this a conscious choice.
    layout: StatementLayout
    # How people name the company in a question (lowercase, no accents); tickers
    # are recognized too. Used by app/rag/query.py to filter the search.
    aliases: tuple[str, ...] = ()
    # Share class quoted when the question names the company, not a ticker: the
    # most traded one (PETR3 and PETR4 have different prices).
    quote_ticker: str | None = None


COMPANIES: dict[str, ScopedCompany] = {
    "9512": ScopedCompany(
        ["PETR3", "PETR4"], StatementLayout.INDUSTRIAL, ("petrobras",), quote_ticker="PETR4"
    ),
    "4170": ScopedCompany(["VALE3"], StatementLayout.INDUSTRIAL, ("vale",), quote_ticker="VALE3"),
    "19348": ScopedCompany(
        ["ITUB3", "ITUB4"],
        StatementLayout.BANK,
        ("itau", "itau unibanco", "banco itau"),
        quote_ticker="ITUB4",
    ),
    "5410": ScopedCompany(["WEGE3"], StatementLayout.INDUSTRIAL, ("weg",), quote_ticker="WEGE3"),
    "23264": ScopedCompany(["ABEV3"], StatementLayout.INDUSTRIAL, ("ambev",), quote_ticker="ABEV3"),
}

# IPE filings worth reading, as (category, type). None = any type.
# Left out on purpose: shareholder meetings, board minutes, trading positions and
# generic market notices. They are most of the volume and rarely answer questions
# about the business.
IPE_FILINGS: set[tuple[str, str | None]] = {
    ("Fato Relevante", None),
    ("Dados Econômico-Financeiros", "Press-release"),
    # Banks (e.g. Itaú) publish their quarterly results under this type instead.
    ("Dados Econômico-Financeiros", "Relatório de Análise Gerencial"),
    ("Comunicado ao Mercado", "Apresentações a analistas/agentes do mercado"),
}

# Document types turned into chunks for search. Analyst presentations are collected
# but not parsed for now: they are 69% of all pages with little text per slide
# (median 559 characters). Adding them back = adding the type here and queuing them.
PARSED_DOC_TYPES: set[str] = {
    "Fato Relevante",
    "Press-release",
    "Relatório de Análise Gerencial",
}

# Document types treated as price events by app/impact: material facts and earnings
# releases. Analyst presentations come out the same day as the release: counting
# them would repeat the same event.
IMPACT_DOC_TYPES: set[str] = {
    "Fato Relevante",
    "Press-release",
    "Relatório de Análise Gerencial",
}

# Structured financial statements loaded from DFP (annual) and ITR (quarterly).
# DMPL (changes in equity) is left out: it has an extra column dimension
# (COLUNA_DF) that the long format table doesn't model.
REPORT_TYPES = ("DFP", "ITR")
STATEMENTS = ("BPA", "BPP", "DRE", "DRA", "DFC_MD", "DFC_MI", "DVA")


def normalize_cvm_code(code: str) -> str:
    """CVM writes the same code as '9512' in some files and '009512' in others."""
    return str(int(code))


def wants_ipe(category: str, doc_type: str) -> bool:
    return (category, None) in IPE_FILINGS or (category, doc_type) in IPE_FILINGS
