from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

import httpx

from app.config import settings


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


class FinnhubProvider:
    """Finnhub API quote provider."""
    URL = "https://finnhub.io/api/v1/quote"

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
        return out


def get_provider() -> QuoteProvider | None:
    """Get a quote provider instance, or None if no API key is configured."""
    return FinnhubProvider(settings.finnhub_api_key) if settings.finnhub_api_key else None
