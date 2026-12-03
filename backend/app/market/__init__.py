"""Market data (prices, multiples, dividends) behind an interface of our own.

The agent never talks to a vendor: it asks `get_market_data(db, kind, ticker)`.
Today the provider is the community dados-b3 MCP (end-of-day data from B3's
COTAHIST and CVM filings); switching provider, or collecting COTAHIST ourselves,
means writing one new provider class.
"""
