from decimal import Decimal

from sqlalchemy import select

from app.models import Investment, InvestmentValueLog
from app import investments_service as svc


class FakeProvider:
    def __init__(self, quotes):
        self.quotes = quotes
        self.requested = []

    async def fetch_quotes(self, symbols):
        self.requested = list(symbols)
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
    log = (await session.scalars(select(InvestmentValueLog))).one()
    assert log.value_base_minor == 40000
    assert log.cost_base_minor == 30000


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


async def test_refresh_resilient_to_fx_unavailable(session, monkeypatch):
    # fx падает только для UAH-позиции, USD — успешно.
    async def fake_fx(amount, cur, on):
        if cur == "UAH":
            raise svc.fx.FxUnavailable("НБУ недоступен")
        return amount, Decimal(1)

    monkeypatch.setattr(svc.fx, "to_eur_minor", fake_fx)
    ok = Investment(
        kind="stock", name="Apple", currency="USD", ticker="AAPL",
        quantity=Decimal("2"), cost_minor=30000, price_source="auto",
    )
    bad = Investment(
        kind="stock", name="Metals", currency="UAH", ticker="MTL",
        quantity=Decimal("3"), cost_minor=15000, price_source="auto",
    )
    session.add_all([ok, bad])
    await session.commit()

    res = await svc.refresh_prices(session, FakeProvider({"AAPL": 20000, "MTL": 5000}))
    await session.refresh(ok)
    await session.refresh(bad)

    # Обе позиции получили цену/стоимость/время — сбой курса не откатывает цену.
    assert ok.unit_price_minor == 20000 and ok.value_minor == 40000
    assert ok.last_priced_at is not None
    assert bad.unit_price_minor == 5000 and bad.value_minor == 15000
    assert bad.last_priced_at is not None
    assert res["updated"] == 2

    # Лог записан только для позиции с успешным fx (ровно 1 строка — USD).
    logs = (await session.scalars(select(InvestmentValueLog))).all()
    assert len(logs) == 1
    assert logs[0].investment_id == ok.id and logs[0].value_base_minor == 40000


async def test_refresh_triggers_alert_when_price_crosses_threshold(session, monkeypatch):
    async def fake_fx(amount, cur, on):
        return amount, Decimal(1)

    monkeypatch.setattr(svc.fx, "to_eur_minor", fake_fx)
    inv = Investment(
        kind="stock", name="Apple", currency="USD", ticker="AAPL",
        quantity=Decimal("1"), cost_minor=15000, price_source="auto",
        alert_price_minor=20000,
    )
    session.add(inv)
    await session.commit()

    res = await svc.refresh_prices(session, FakeProvider({"AAPL": 20000}))  # цена == порог → срабатывает
    await session.refresh(inv)

    assert inv.unit_price_minor == 20000
    assert str(inv.id) in res["alerts"]


async def test_refresh_no_alert_when_price_below_threshold(session, monkeypatch):
    async def fake_fx(amount, cur, on):
        return amount, Decimal(1)

    monkeypatch.setattr(svc.fx, "to_eur_minor", fake_fx)
    inv = Investment(
        kind="stock", name="Apple", currency="USD", ticker="AAPL",
        quantity=Decimal("1"), cost_minor=15000, price_source="auto",
        alert_price_minor=20000,
    )
    session.add(inv)
    await session.commit()

    res = await svc.refresh_prices(session, FakeProvider({"AAPL": 19999}))  # ниже порога
    await session.refresh(inv)

    assert inv.unit_price_minor == 19999
    assert str(inv.id) not in res["alerts"]
    assert res["alerts"] == []


async def test_refresh_skips_position_with_null_quantity(session, monkeypatch):
    """quantity=None достижим через прямой API/patch (не проходит create-валидацию,
    но существующая запись может быть проставлена так). refresh_prices не должен
    падать на int(Decimal(None) * price) — такую позицию просто пропускаем."""
    monkeypatch.setattr(svc.fx, "to_eur_minor", lambda a, c, o: (a, Decimal(1)))
    inv = Investment(
        kind="stock", name="No qty", currency="USD", ticker="NOQ",
        quantity=None, price_source="auto",
    )
    session.add(inv)
    await session.commit()

    res = await svc.refresh_prices(session, FakeProvider({"NOQ": 12345}))
    await session.refresh(inv)

    assert inv.unit_price_minor is None
    assert inv.value_minor == 0
    assert res["updated"] == 0 and res["failed"] == [] and res["alerts"] == []
    assert (await session.scalars(select(InvestmentValueLog))).all() == []


async def test_refresh_skips_manual(session, monkeypatch):
    monkeypatch.setattr(svc.fx, "to_eur_minor", lambda a, c, o: (a, Decimal(1)))
    inv = Investment(
        kind="stock", name="Manual pos", currency="USD", ticker="MAN",
        quantity=Decimal("1"), price_source="manual",
    )
    session.add(inv)
    await session.commit()

    provider = FakeProvider({"MAN": 99999})
    res = await svc.refresh_prices(session, provider)
    await session.refresh(inv)

    # Ручную позицию не трогаем: тикер не запрашивается, цена не меняется, лога нет.
    assert "MAN" not in provider.requested
    assert inv.unit_price_minor is None
    assert res["updated"] == 0 and res["failed"] == [] and res["alerts"] == []
    assert (await session.scalars(select(InvestmentValueLog))).all() == []
