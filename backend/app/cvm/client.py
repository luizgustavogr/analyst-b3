"""HTTP access to CVM: the open data portal (CSV/ZIP files) and RAD (the filed PDFs)."""

from pathlib import Path

import httpx

from app.core.config import Settings

# Status codes worth trying again: rate limiting and server-side failures.
_TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}


def registry_url(settings: Settings) -> str:
    return f"{settings.cvm_base_url}/CAD/DADOS/cad_cia_aberta.csv"


def ipe_url(settings: Settings, year: int) -> str:
    return f"{settings.cvm_base_url}/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip"


def statements_url(settings: Settings, report_type: str, year: int) -> str:
    kind = report_type.upper()
    return f"{settings.cvm_base_url}/DOC/{kind}/DADOS/{kind.lower()}_cia_aberta_{year}.zip"


def is_transient(exc: BaseException) -> bool:
    """True for failures that may go away on their own (network, CVM overloaded)."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _TRANSIENT_STATUS
    return isinstance(exc, httpx.TransportError)


def is_not_found(exc: BaseException) -> bool:
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404


class CvmClient:
    def __init__(self, settings: Settings) -> None:
        self._http = httpx.Client(
            timeout=settings.cvm_http_timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "analista-b3/0.1 (CVM open data collector)"},
        )

    def __enter__(self) -> "CvmClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self._http.close()

    def get_bytes(self, url: str) -> bytes:
        response = self._http.get(url)
        response.raise_for_status()
        return response.content

    def download_to_file(self, url: str, dest: Path) -> None:
        """Streams to disk: the yearly ZIPs are tens of MB and don't need to sit in memory."""
        with self._http.stream("GET", url) as response:
            response.raise_for_status()
            with dest.open("wb") as file:
                for chunk in response.iter_bytes(chunk_size=1 << 20):
                    file.write(chunk)
