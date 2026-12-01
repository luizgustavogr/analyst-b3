"""What is collected: which companies and which kinds of filing.

Kept in code (not in the database) because changing the scope is a product
decision that should go through review, like any other change.
"""

# CVM code -> B3 tickers. CVM's registry has no tickers, so they live here.
COMPANIES: dict[str, list[str]] = {
    "9512": ["PETR3", "PETR4"],  # Petrobras
    "4170": ["VALE3"],  # Vale
    "19348": ["ITUB3", "ITUB4"],  # Itaú Unibanco
    "5410": ["WEGE3"],  # WEG
    "23264": ["ABEV3"],  # Ambev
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
