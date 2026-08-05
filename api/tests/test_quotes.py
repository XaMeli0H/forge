import httpx

from app.quotes import FinnhubProvider


async def test_fetch_quotes_batch():
    """Test that FinnhubProvider batches requests to Finnhub API (one symbol per request)."""
    seen = []

    async def handler(request):
        seen.append(dict(request.url.params)["symbol"])
        return httpx.Response(200, json={"c": 195.12})  # current price

    prov = FinnhubProvider(api_key="k", transport=httpx.MockTransport(handler))
    out = await prov.fetch_quotes(["AAPL", "MSFT"])
    assert out == {"AAPL": 19512, "MSFT": 19512} and set(seen) == {"AAPL", "MSFT"}


async def test_fetch_quotes_partial_failure():
    """Test that FinnhubProvider continues on error for some symbols (partial success)."""

    async def handler(request):
        sym = dict(request.url.params)["symbol"]
        if sym == "BAD":
            return httpx.Response(429)
        return httpx.Response(200, json={"c": 10.0})

    prov = FinnhubProvider(api_key="k", transport=httpx.MockTransport(handler))
    out = await prov.fetch_quotes(["AAPL", "BAD"])
    assert out == {"AAPL": 1000}  # BAD пропущен, не падаем


async def test_fetch_quotes_non_numeric_price():
    """Test that a 200 response with a non-numeric price field is skipped, not fatal."""

    async def handler(request):
        sym = dict(request.url.params)["symbol"]
        if sym == "WEIRD":
            return httpx.Response(200, json={"c": "N/A"})  # non-numeric price
        return httpx.Response(200, json={"c": 10.0})

    prov = FinnhubProvider(api_key="k", transport=httpx.MockTransport(handler))
    out = await prov.fetch_quotes(["WEIRD", "AAPL"])
    assert out == {"AAPL": 1000}  # WEIRD пропущен (нечисловая цена), вызов не падает
