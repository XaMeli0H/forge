from decimal import Decimal

from sqlalchemy import select

from app.models import Investment, InvestmentValueLog
from app import investments_service as svc


class FakeProvider:
    def __init__(self, quotes):
        self.quotes = quotes

    async def fetch_quotes(self, symbols):
        return {s: self.quotes[s] for s in symbols if s in self.quotes}


async def test_refresh_updates_stock_and_logs(session, monkeypatch):
    async def fake_fx(amount, cur, on):
        return amount, Decimal(1)  # USD==EUR для теста

    monkeypatch.setattr(svc.fx, "to_eur_minor", fake_fx)
    inv = Investment(
        kind="stock", name="Apple", currency="USD", ticker="AAPL",
        quantity=Decimal("2"), cost_minor=30000, price_source="auto",
    )
    session.add(inv)
    await session.commit()
    res = await svc.refresh_prices(session, FakeProvider({"AAPL": 20000}))  # 200.00
    await session.refresh(inv)
    assert inv.unit_price_minor == 20000 and inv.value_minor == 40000  # 2*200
    assert res["updated"] == 1 and res["failed"] == []
    assert (await session.scalars(select(InvestmentValueLog))).one().value_base_minor == 40000


async def test_refresh_reports_failed(session, monkeypatch):
    monkeypatch.setattr(svc.fx, "to_eur_minor", lambda a, c, o: (a, Decimal(1)))
    inv = Investment(
        kind="stock", name="X", currency="USD", ticker="ZZZZ",
        quantity=Decimal("1"), price_source="auto",
    )
    session.add(inv)
    await session.commit()
    res = await svc.refresh_prices(session, FakeProvider({}))
    assert res["updated"] == 0 and res["failed"] == ["ZZZZ"]
