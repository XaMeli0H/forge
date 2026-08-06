from app import quotes
from decimal import Decimal


async def test_refresh_endpoint(client, session, monkeypatch):
    """Test that refresh-prices endpoint updates investment prices."""
    class P:
        async def fetch_quotes(self, syms):
            return {"AAPL": 15000}

    monkeypatch.setattr(quotes, "get_provider", lambda: P())
    from app.models import Investment

    inv = Investment(
        kind="stock",
        name="Apple",
        currency="USD",
        ticker="AAPL",
        quantity=Decimal("1"),
        price_source="auto",
    )
    session.add(inv)
    await session.commit()

    async def fake_fx(amount, currency, on):
        return amount, __import__("decimal").Decimal(1)

    monkeypatch.setattr("app.investments_service.fx.to_eur_minor", fake_fx)
    r = await client.post("/investments/refresh-prices")
    assert r.status_code == 200 and r.json()["updated"] == 1


async def test_refresh_no_provider(client, session, monkeypatch):
    """Test that refresh-prices endpoint returns provider=None when no provider is configured."""
    monkeypatch.setattr(quotes, "get_provider", lambda: None)
    r = await client.post("/investments/refresh-prices")
    assert r.status_code == 200 and r.json()["provider"] is None
