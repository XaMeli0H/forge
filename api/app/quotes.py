from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

import httpx

from app.config import settings
from app.obs import timed


class QuoteError(Exception):
    """Exception raised when quote fetching fails."""
    pass


class QuoteProvider(Protocol):
    """Protocol for quote providers."""
    async def fetch_quotes(self, symbols: list[str]) -> dict[str, int]:
        """
        Fetch quotes for multiple symbols.

        Returns a dictionary mapping symbol to price in minor units (e.g., cents for USD).
        """
        ...

    async def search(self, q: str) -> list[dict]:
        """
        Search for ticker symbols matching a query string.

        Returns a list of dicts with keys: ticker, name, currency.
        """
        ...


class FinnhubProvider:
    """Finnhub API quote provider."""
    URL = "https://finnhub.io/api/v1/quote"
    SEARCH_URL = "https://finnhub.io/api/v1/search"
    SEARCH_LIMIT = 10

    def __init__(self, api_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self._key = api_key
        self._transport = transport

    async def fetch_quotes(self, symbols: list[str]) -> dict[str, int]:
        """
        Fetch quotes for multiple symbols from Finnhub API.

        Finnhub API returns one symbol per request, so we batch them using a single AsyncClient.
        Supports partial success: if one symbol fails, we continue with the others.

        Args:
            symbols: List of stock symbols (e.g., ["AAPL", "MSFT"])

        Returns:
            Dictionary mapping symbol to price in minor units (cents for USD stocks).
            Failed symbols are omitted from the result.
        """
        out: dict[str, int] = {}
        with timed("quotes.fetch", symbols=len(symbols)) as ctx:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
                for sym in symbols:
                    try:
                        r = await c.get(self.URL, params={"symbol": sym, "token": self._key})
                        r.raise_for_status()
                        price = r.json().get("c")
                        if price:
                            # Convert price to minor units (e.g., cents)
                            # multiply by 100 and round to nearest integer
                            out[sym] = int((Decimal(str(price)) * 100).quantize(Decimal(1), ROUND_HALF_UP))
                    except (httpx.HTTPError, ValueError, ArithmeticError):
                        # Partial success: continue with other symbols.
                        # ArithmeticError covers decimal.InvalidOperation raised when the
                        # returned price field is present but not a valid number (e.g. "N/A").
                        continue
            ctx["success"] = len(out)
            ctx["failed"] = len(symbols) - len(out)
        return out

    async def search(self, q: str) -> list[dict]:
        """
        Search for ticker symbols matching a query string via Finnhub's /search endpoint.

        Finnhub's search response doesn't include currency, so we default it to "USD"
        (a deliberate simplification — the user can correct it when adding the position).

        Returns an empty list on any HTTP/parsing error instead of raising, and limits
        the result to the first SEARCH_LIMIT matches.
        """
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
                r = await c.get(self.SEARCH_URL, params={"q": q, "token": self._key})
                r.raise_for_status()
                results = r.json().get("result", [])
        except (httpx.HTTPError, ValueError):
            return []
        return [
            {"ticker": item["symbol"], "name": item["description"], "currency": "USD"}
            for item in results[: self.SEARCH_LIMIT]
        ]


def get_provider() -> QuoteProvider | None:
    """Get a quote provider instance, or None if no API key is configured."""
    return FinnhubProvider(settings.finnhub_api_key) if settings.finnhub_api_key else None
