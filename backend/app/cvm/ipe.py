"""IPE index (ipe_cia_aberta_<year>.csv): every non-periodic filing and its download link.

IPE covers material facts, earnings releases, presentations and more. Each
row is one filing; the PDF itself is downloaded later from the row's link.
"""

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from urllib.parse import parse_qs, urlparse

from app.cvm.client import is_cvm_url
from app.cvm.scope import normalize_cvm_code, wants_ipe


@dataclass(frozen=True)
class Filing:
    cvm_code: str
    source_id: str  # RAD's numSequencia: unique per filing, including each re-filing
    category: str
    type: str
    species: str
    subject: str
    reference_date: date
    delivered_on: date  # Data_Entrega: when it reached CVM and became public
    version: int
    url: str

    @property
    def doc_type(self) -> str:
        return (self.type or self.category)[:100]

    @property
    def title(self) -> str:
        return self.subject or self.species or self.doc_type

    @property
    def group_key(self) -> tuple[str, ...]:
        """Identifies the logical document across its versions.

        A re-filing gets a NEW numSequencia, so versions are linked by what they
        describe: same company, kind of filing, subject and reference date.
        """
        return (
            self.cvm_code,
            self.category,
            self.type,
            self.species,
            self.subject,
            self.reference_date.isoformat(),
        )


def _sequence_number(url: str) -> str:
    return parse_qs(urlparse(url).query)["numSequencia"][0]


def parse_ipe(lines: Iterable[str], cvm_codes: set[str]) -> list[Filing]:
    """Filings of the in-scope companies and kinds, without repeated rows."""
    filings: dict[str, Filing] = {}
    for row in csv.DictReader(lines, delimiter=";"):
        code = normalize_cvm_code(row["Codigo_CVM"])
        if code not in cvm_codes or not wants_ipe(row["Categoria"], row["Tipo"]):
            continue
        # The link is stored, shown to users ("Original na CVM") and downloaded by
        # the worker: one outside CVM's HTTPS hosts never gets in.
        if not is_cvm_url(row["Link_Download"]):
            continue
        source_id = _sequence_number(row["Link_Download"])
        # Some rows have no reference date; the delivery date is the closest substitute.
        reference = row["Data_Referencia"] or row["Data_Entrega"]
        filings[source_id] = Filing(
            cvm_code=code,
            source_id=source_id,
            category=row["Categoria"].strip(),
            type=row["Tipo"].strip(),
            species=row["Especie"].strip(),
            subject=row["Assunto"].strip(),
            reference_date=date.fromisoformat(reference),
            delivered_on=date.fromisoformat(row["Data_Entrega"]),
            version=int(row["Versao"] or 1),
            url=row["Link_Download"],
        )
    return list(filings.values())


def latest_flags(filings: Iterable[Filing]) -> dict[str, bool]:
    """source_id -> whether it is the most recent version of its logical document."""
    latest: dict[tuple[str, ...], Filing] = {}
    for filing in filings:
        current = latest.get(filing.group_key)
        # Highest version wins; ties go to the later filing (higher sequence number).
        if current is None or (filing.version, int(filing.source_id)) > (
            current.version,
            int(current.source_id),
        ):
            latest[filing.group_key] = filing
    winners = {f.source_id for f in latest.values()}
    return {f.source_id: f.source_id in winners for f in filings}
