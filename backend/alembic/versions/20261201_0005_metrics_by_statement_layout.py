"""metrics catalog, account mappings per chart of accounts and the company_metrics view

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01

Banks file with a different chart of accounts: net income is 3.11 for an
industrial company and 3.09 for a bank, and 2.03 is equity for one and
financial liabilities for the other. Querying account codes directly gives
silently wrong numbers, so metrics are read through a mapping per layout.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BANKS = ("19348",)  # Itaú Unibanco; from now on the collection sets it from scope.py

# name, kind, description (shown to whoever asks for metrics, including the LLM)
METRICS = [
    # Same meaning for both layouts
    (
        "lucro_liquido",
        "flow",
        "Lucro líquido consolidado do período, incluindo a parte dos acionistas não controladores.",
    ),
    (
        "lucro_liquido_controladores",
        "flow",
        "Lucro líquido atribuído aos acionistas da controladora: o número divulgado como "
        "'lucro' da empresa.",
    ),
    ("ativo_total", "stock", "Ativo total."),
    (
        "patrimonio_liquido",
        "stock",
        "Patrimônio líquido consolidado, incluindo acionistas não controladores.",
    ),
    ("caixa_e_equivalentes", "stock", "Caixa e equivalentes de caixa."),
    # Industrial only
    ("receita_liquida", "flow", "Receita líquida de venda de bens e/ou serviços."),
    ("lucro_bruto", "flow", "Receita líquida menos o custo dos bens e serviços vendidos."),
    ("ebit", "flow", "Resultado antes do resultado financeiro e dos tributos (EBIT)."),
    ("resultado_financeiro", "flow", "Receitas financeiras menos despesas financeiras."),
    ("ativo_circulante", "stock", "Ativo circulante (realizável em até 12 meses)."),
    ("passivo_circulante", "stock", "Passivo circulante (exigível em até 12 meses)."),
    ("caixa_e_aplicacoes", "stock", "Caixa e equivalentes de caixa mais aplicações financeiras."),
    # The market uses both definitions of debt (Petrobras reports it with leases,
    # Vale highlights it without), so both exist, with explicit names.
    (
        "divida_bruta",
        "stock",
        "Empréstimos, financiamentos, debêntures e arrendamentos (IFRS 16), de curto e longo "
        "prazo. Só inclui arrendamentos registrados na conta padrão da CVM: algumas empresas "
        "(ex.: WEG, Ambev) os registram em outras contas, e para elas o valor fica subestimado.",
    ),
    (
        "divida_liquida",
        "stock",
        "Dívida bruta (com arrendamentos) menos caixa, equivalentes e aplicações financeiras. "
        "Mesma ressalva da divida_bruta sobre arrendamentos fora da conta padrão.",
    ),
    (
        "divida_bruta_sem_arrendamentos",
        "stock",
        "Empréstimos, financiamentos e debêntures de curto e longo prazo, sem arrendamentos.",
    ),
    (
        "divida_liquida_sem_arrendamentos",
        "stock",
        "Dívida bruta sem arrendamentos menos caixa, equivalentes e aplicações financeiras.",
    ),
    # Bank only
    (
        "receita_intermediacao_financeira",
        "flow",
        "Receitas da intermediação financeira (juros e rendas de crédito, títulos etc.). "
        "Não é comparável à receita de empresas não financeiras.",
    ),
    (
        "despesa_intermediacao_financeira",
        "flow",
        "Despesas da intermediação financeira (captação, provisões para perdas de crédito etc.).",
    ),
    (
        "resultado_bruto_intermediacao",
        "flow",
        "Receitas menos despesas da intermediação financeira.",
    ),
]

# Industrial debt and cash accounts. Sub-codes are standard across companies:
# .01 loans and financing, .02 debentures, .03 lease financing. The parent
# accounts (2.01.04 short term, 2.02.01 long term) already include all three.
DEBT_WITH_LEASES = [("BPP", "2.01.04"), ("BPP", "2.02.01")]
DEBT_NO_LEASES = [
    ("BPP", "2.01.04.01"),
    ("BPP", "2.01.04.02"),
    ("BPP", "2.02.01.01"),
    ("BPP", "2.02.01.02"),
]
CASH_AND_INVESTMENTS = [("BPA", "1.01.01"), ("BPA", "1.01.02")]

# metric, layout, statement, account_code, sign
MAPPINGS = [
    ("lucro_liquido", "industrial", "DRE", "3.11", 1),
    ("lucro_liquido", "bank", "DRE", "3.09", 1),
    ("lucro_liquido_controladores", "industrial", "DRE", "3.11.01", 1),
    ("lucro_liquido_controladores", "bank", "DRE", "3.09.01", 1),
    ("ativo_total", "industrial", "BPA", "1", 1),
    ("ativo_total", "bank", "BPA", "1", 1),
    ("patrimonio_liquido", "industrial", "BPP", "2.03", 1),
    ("patrimonio_liquido", "bank", "BPP", "2.08", 1),
    ("caixa_e_equivalentes", "industrial", "BPA", "1.01.01", 1),
    ("caixa_e_equivalentes", "bank", "BPA", "1.01", 1),
    ("receita_liquida", "industrial", "DRE", "3.01", 1),
    ("lucro_bruto", "industrial", "DRE", "3.03", 1),
    ("ebit", "industrial", "DRE", "3.05", 1),
    ("resultado_financeiro", "industrial", "DRE", "3.06", 1),
    ("ativo_circulante", "industrial", "BPA", "1.01", 1),
    ("passivo_circulante", "industrial", "BPP", "2.01", 1),
    *[("caixa_e_aplicacoes", "industrial", s, a, 1) for s, a in CASH_AND_INVESTMENTS],
    *[("divida_bruta", "industrial", s, a, 1) for s, a in DEBT_WITH_LEASES],
    *[("divida_liquida", "industrial", s, a, 1) for s, a in DEBT_WITH_LEASES],
    *[("divida_liquida", "industrial", s, a, -1) for s, a in CASH_AND_INVESTMENTS],
    *[("divida_bruta_sem_arrendamentos", "industrial", s, a, 1) for s, a in DEBT_NO_LEASES],
    *[("divida_liquida_sem_arrendamentos", "industrial", s, a, 1) for s, a in DEBT_NO_LEASES],
    *[
        ("divida_liquida_sem_arrendamentos", "industrial", s, a, -1)
        for s, a in CASH_AND_INVESTMENTS
    ],
    ("receita_intermediacao_financeira", "bank", "DRE", "3.01", 1),
    ("despesa_intermediacao_financeira", "bank", "DRE", "3.02", 1),
    ("resultado_bruto_intermediacao", "bank", "DRE", "3.03", 1),
]

COMPANY_METRICS = """
CREATE VIEW company_metrics AS
WITH lines AS (
    -- The same period shows up in several filings (e.g. the year-end balance is
    -- the comparison column of the next quarter's ITR). The most recent filing
    -- wins, since it carries any restatement.
    SELECT DISTINCT ON (fs.company_id, m.metric, m.account_code, fs.consolidated,
                        fs.period_start, fs.period_end)
           fs.company_id, m.metric, m.account_code, fs.consolidated,
           fs.period_start, fs.period_end, fs.report_type, fs.reference_date,
           fs.value * m.sign AS value
      FROM financial_statements fs
      JOIN companies c ON c.id = fs.company_id
      JOIN account_mappings m
        ON m.layout = c.statement_layout
       AND m.statement = fs.statement
       AND m.account_code = fs.account_code
     WHERE fs.is_latest
     ORDER BY fs.company_id, m.metric, m.account_code, fs.consolidated,
              fs.period_start, fs.period_end, fs.reference_date DESC
),
components AS (
    SELECT metric, layout, count(*) AS accounts FROM account_mappings GROUP BY 1, 2
)
SELECT c.id AS company_id,
       c.tickers[1] AS ticker,
       l.metric,
       l.consolidated,
       l.period_start,
       l.period_end,
       -- 3 = a quarter, 6/9 = year to date, 12 = a year; NULL for balance sheet items.
       CASE WHEN l.period_start IS NOT NULL THEN
           (EXTRACT(YEAR FROM age(l.period_end + 1, l.period_start)) * 12
            + EXTRACT(MONTH FROM age(l.period_end + 1, l.period_start)))::int
       END AS months,
       sum(l.value) AS value,
       max(l.reference_date) AS source_reference_date,
       -- 'DFP', 'ITR' or both, to cite where the number came from.
       string_agg(DISTINCT l.report_type, ',') AS source_report_types
  FROM lines l
  JOIN companies c ON c.id = l.company_id
  JOIN components k ON k.metric = l.metric AND k.layout = c.statement_layout
 GROUP BY c.id, c.tickers[1], l.metric, l.consolidated, l.period_start, l.period_end, k.accounts
-- All or nothing: a metric missing one of its accounts would be a wrong number.
HAVING count(*) = k.accounts
"""


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column(
            "statement_layout", sa.String(length=20), server_default="industrial", nullable=False
        ),
    )
    op.execute(
        "ALTER TABLE companies ADD CONSTRAINT ck_companies_statement_layout "
        "CHECK (statement_layout IN ('industrial', 'bank'))"
    )
    banks = ", ".join(f"'{code}'" for code in BANKS)
    op.execute(f"UPDATE companies SET statement_layout = 'bank' WHERE cvm_code IN ({banks})")

    metrics = op.create_table(
        "metrics",
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_metrics")),
        sa.CheckConstraint("kind IN ('flow', 'stock')", name=op.f("ck_metrics_kind")),
    )
    mappings = op.create_table(
        "account_mappings",
        sa.Column("metric", sa.String(length=50), nullable=False),
        sa.Column("layout", sa.String(length=20), nullable=False),
        sa.Column("statement", sa.String(length=10), nullable=False),
        sa.Column("account_code", sa.String(length=30), nullable=False),
        sa.Column("sign", sa.SmallInteger(), server_default="1", nullable=False),
        sa.ForeignKeyConstraint(
            ["metric"],
            ["metrics.name"],
            name=op.f("fk_account_mappings_metric_metrics"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "metric", "layout", "statement", "account_code", name=op.f("pk_account_mappings")
        ),
        sa.CheckConstraint(
            "layout IN ('industrial', 'bank')",
            name=op.f("ck_account_mappings_account_mapping_layout"),
        ),
        sa.CheckConstraint("sign IN (-1, 1)", name=op.f("ck_account_mappings_sign")),
    )
    op.bulk_insert(metrics, [{"name": n, "kind": k, "description": d} for n, k, d in METRICS])
    op.bulk_insert(
        mappings,
        [
            {"metric": m, "layout": lay, "statement": s, "account_code": a, "sign": sign}
            for m, lay, s, a, sign in MAPPINGS
        ],
    )
    op.execute(COMPANY_METRICS)


def downgrade() -> None:
    op.execute("DROP VIEW company_metrics")
    op.drop_table("account_mappings")
    op.drop_table("metrics")
    op.execute("ALTER TABLE companies DROP CONSTRAINT ck_companies_statement_layout")
    op.drop_column("companies", "statement_layout")
