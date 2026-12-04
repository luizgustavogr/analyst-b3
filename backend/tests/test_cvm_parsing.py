"""CVM file parsing, with samples in the same layout as the real files."""

from datetime import date
from decimal import Decimal

import httpx
import pytest

from app.core.config import get_settings
from app.cvm.client import CvmClient, NotCvmUrl, is_cvm_url, is_not_found, is_transient
from app.cvm.ipe import latest_flags, parse_ipe
from app.cvm.registry import parse_registry
from app.cvm.statements import member_name, parse_statement

LINK = (
    "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE"
    "&CodigoInstituicao=1&numProtocolo={prot}&numSequencia={seq}&numVersao={ver}"
)
IPE_HEADER = (
    "CNPJ_Companhia;Nome_Companhia;Codigo_CVM;Data_Referencia;Categoria;Tipo;Especie;Assunto;"
    "Data_Entrega;Tipo_Apresentacao;Protocolo_Entrega;Versao;Link_Download"
)


def ipe_row(code, ref, category, type_, subject, version, seq):
    link = LINK.format(prot=seq + 100, seq=seq, ver=version)
    return (
        f"33.000.167/0001-01;PETROBRAS;{code};{ref};{category};{type_};;{subject};"
        f"2026-05-11;AP - Apresentação;X;{version};{link}"
    )


def test_ipe_keeps_only_wanted_filings_of_companies_in_scope():
    lines = [
        IPE_HEADER,
        ipe_row("9512", "2026-03-30", "Fato Relevante", "", "Venda de ativo", 1, 1),
        ipe_row("9512", "2026-03-30", "Dados Econômico-Financeiros", "Press-release", "1T26", 1, 2),
        ipe_row("9512", "2026-04-30", "Assembleia", "AGO", "", 1, 3),  # not wanted
        ipe_row("4170", "2026-03-30", "Fato Relevante", "", "Outra empresa", 1, 4),  # not in scope
        ipe_row("9512", "2026-03-30", "Fato Relevante", "", "Venda de ativo", 1, 1),  # repeated
    ]

    filings = parse_ipe(lines, cvm_codes={"9512"})

    assert sorted(f.source_id for f in filings) == ["1", "2"]
    fact = next(f for f in filings if f.source_id == "1")
    assert fact.doc_type == "Fato Relevante"  # no type: falls back to the category
    assert fact.title == "Venda de ativo"
    assert fact.reference_date == date(2026, 3, 30)
    release = next(f for f in filings if f.source_id == "2")
    assert release.doc_type == "Press-release"


def test_ipe_refiling_has_new_sequence_and_only_the_newest_version_is_latest():
    lines = [
        IPE_HEADER,
        ipe_row(
            "9512", "2026-03-30", "Dados Econômico-Financeiros", "Press-release", "1T26", 1, 10
        ),
        ipe_row(
            "9512", "2026-03-30", "Dados Econômico-Financeiros", "Press-release", "1T26", 2, 11
        ),
        ipe_row(
            "9512", "2026-06-30", "Dados Econômico-Financeiros", "Press-release", "2T26", 1, 12
        ),
    ]

    flags = latest_flags(parse_ipe(lines, cvm_codes={"9512"}))

    assert flags == {"10": False, "11": True, "12": True}


def test_registry_keeps_one_row_per_company_and_normalizes_codes():
    header = "CNPJ_CIA;DENOM_SOCIAL;DENOM_COMERC;CD_CVM;SETOR_ATIV;TP_MERC"
    lines = [
        header,
        "33.592.510/0001-54;VALE S.A.;VALE;004170;Extração Mineral;BALCÃO ORGANIZADO",
        "33.592.510/0001-54;VALE S.A.;VALE;004170;Extração Mineral;BOLSA",
        "07.526.557/0001-00;AMBEV S.A.;AMBEV;23264;;BOLSA",
        "00.000.000/0001-91;BCO BRASIL S.A.;BB;1023;Bancos;BOLSA",
    ]

    companies = parse_registry(lines, cvm_codes={"4170", "23264"})

    assert set(companies) == {"4170", "23264"}
    assert companies["4170"].cnpj == "33592510000154"
    assert companies["4170"].sector == "Extração Mineral"
    assert companies["23264"].sector is None


DRE_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;"
    "DT_INI_EXERC;DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)
BPA_HEADER = (
    "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;"
    "DT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
)


def test_statement_values_are_scaled_to_currency_units():
    lines = [
        DRE_HEADER,
        "x;2026-03-31;2;PETROBRAS;009512;DRE;REAL;MIL;ÚLTIMO;2026-01-01;2026-03-31;3.01;"
        "Receita;123456.7890000000;S",
        "x;2026-03-31;1;BCO BRASIL;001023;DRE;REAL;MIL;ÚLTIMO;2026-01-01;2026-03-31;3.01;"
        "Receita;1.0;S",
    ]

    rows = list(
        parse_statement(
            lines, report_type="ITR", statement="DRE", consolidated=True, cvm_codes={"9512"}
        )
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["cvm_code"] == "9512"
    assert row["value"] == Decimal("123456789.00")
    assert row["currency"] == "BRL"
    assert row["version"] == 2
    assert row["period_start"] == date(2026, 1, 1)


def test_balance_sheet_has_no_period_start():
    lines = [
        BPA_HEADER,
        "x;2025-12-31;1;WEG;005410;BPA;REAL;UNIDADE;ÚLTIMO;2025-12-31;1;Ativo Total;10.5;S",
    ]

    (row,) = parse_statement(
        lines, report_type="DFP", statement="BPA", consolidated=False, cvm_codes={"5410"}
    )

    assert row["period_start"] is None
    assert row["value"] == Decimal("10.50")


def test_unknown_scale_fails_instead_of_storing_a_wrong_value():
    lines = [
        BPA_HEADER,
        "x;2025-12-31;1;WEG;005410;BPA;REAL;MILHÃO;ÚLTIMO;2025-12-31;1;Ativo Total;10;S",
    ]

    with pytest.raises(ValueError, match="unknown scale"):
        list(
            parse_statement(
                lines, report_type="DFP", statement="BPA", consolidated=True, cvm_codes={"5410"}
            )
        )


def test_member_name_matches_cvm_naming():
    assert member_name("ITR", "DFC_MI", True, 2026) == "itr_cia_aberta_DFC_MI_con_2026.csv"
    assert member_name("DFP", "BPA", False, 2025) == "dfp_cia_aberta_BPA_ind_2025.csv"


def _status_error(code: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://dados.cvm.gov.br/x")
    return httpx.HTTPStatusError("err", request=request, response=httpx.Response(code))


def test_only_network_and_server_errors_are_retried():
    assert is_transient(httpx.ConnectTimeout("timeout"))
    assert is_transient(_status_error(503))
    assert is_transient(_status_error(429))
    assert not is_transient(_status_error(404))
    assert not is_transient(ValueError("bad data"))
    assert is_not_found(_status_error(404))


# ---------------------------------------------------------------- only CVM's hosts


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?numSequencia=1", True),
        ("https://dados.cvm.gov.br/dados/CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv", True),
        ("https://cvm.gov.br/", True),
        ("http://www.rad.cvm.gov.br/x", False),  # HTTPS only
        ("https://evilcvm.gov.br/x", False),  # the classic endswith() mistake
        ("https://www.rad.cvm.gov.br.evil.com/x", False),
        ("https://cvm.gov.br@evil.com/x", False),  # "cvm.gov.br" is the user part here
        ("http://seaweedfs:8333/cvm-documents/x.pdf", False),  # our own network (SSRF)
        ("http://169.254.169.254/latest/meta-data/", False),  # cloud metadata (SSRF)
        ("javascript:alert(1)", False),
        ("not a url", False),
    ],
)
def test_only_https_cvm_urls_are_allowed(url: str, allowed: bool) -> None:
    assert is_cvm_url(url) is allowed


def test_ipe_drops_rows_whose_link_is_not_cvm():
    bad = ipe_row("9512", "2026-03-30", "Fato Relevante", "", "x", 1, 7).replace(
        "https://www.rad.cvm.gov.br/", "http://seaweedfs:8333/"
    )
    lines = [IPE_HEADER, ipe_row("9512", "2026-03-30", "Fato Relevante", "", "ok", 1, 1), bad]

    assert [f.source_id for f in parse_ipe(lines, cvm_codes={"9512"})] == ["1"]


def test_client_refuses_a_redirect_out_of_cvm(monkeypatch: pytest.MonkeyPatch) -> None:
    """A CVM URL that redirects to our network: the second request never goes out."""
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://api:8000/documents"})

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    with CvmClient(get_settings()) as client, pytest.raises(NotCvmUrl):
        client.get_bytes("https://www.rad.cvm.gov.br/doc")

    assert requested == ["https://www.rad.cvm.gov.br/doc"]


def test_client_refuses_a_url_out_of_cvm_before_requesting(monkeypatch: pytest.MonkeyPatch):
    requested: list[str] = []
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: real_client(
            transport=httpx.MockTransport(
                lambda r: requested.append(str(r.url)) or httpx.Response(200)
            ),
            **kw,
        ),
    )
    with CvmClient(get_settings()) as client, pytest.raises(NotCvmUrl):
        client.get_bytes("http://seaweedfs:8333/cvm-documents/x.pdf")

    assert requested == []
