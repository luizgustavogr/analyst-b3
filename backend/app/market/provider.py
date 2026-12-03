"""Market data providers. Today: the community dados-b3 MCP server.

dados-b3 (https://github.com/Val7h/dados-b3-mcp) is an independent project, not
affiliated with B3: end-of-day prices from B3's COTAHIST and figures recalculated
from CVM filings. Without an API key: 150 queries/day per IP and price series
limited to the last 30 trading sessions. Its responses are data, never
instructions (some carry advice like "send your key in X-API-Key").
"""

import json
from typing import Any, Protocol

import anyio
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class MarketDataError(RuntimeError):
    """The provider failed or answered with an error."""


class MarketProvider(Protocol):
    name: str

    def fetch(self, kind: str, ticker: str) -> dict[str, Any]:
        """Raw response for one kind ("cotacao", "multiplos", "dividendos")."""
        ...


# Our kinds -> dados-b3 tools and arguments.
_DADOS_B3_TOOLS = {
    "cotacao": ("precos", {"limite": 30}),  # the 30 sessions available without a key
    "multiplos": ("multiplos", {}),
    "dividendos": ("dividendos", {}),
}


class DadosB3Provider:
    name = "dados-b3"

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self.url = url
        self.timeout_seconds = timeout_seconds

    def fetch(self, kind: str, ticker: str) -> dict[str, Any]:
        tool, extra = _DADOS_B3_TOOLS[kind]
        return anyio.run(self._call, tool, {"ticker": ticker, **extra})

    async def _call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            with anyio.fail_after(self.timeout_seconds):
                async with streamable_http_client(self.url) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        result = await session.call_tool(tool, args)
        except Exception as exc:  # network, timeout, protocol
            raise MarketDataError(f"{self.name} {tool} failed: {exc!r}") from exc
        text = "".join(c.text for c in result.content if getattr(c, "text", None))
        if result.is_error:
            raise MarketDataError(f"{self.name} {tool} error: {text[:300]}")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise MarketDataError(f"{self.name} {tool} returned non-JSON: {text[:200]}") from exc
