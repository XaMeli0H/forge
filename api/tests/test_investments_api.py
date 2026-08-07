from decimal import Decimal

from sqlalchemy import select

from app import fx, quotes
from app.models import InvestmentValueLog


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


async def test_symbol_search_endpoint(client, session, monkeypatch):
    """Test that /investments/symbol-search proxies to the provider's search method."""
    class P:
        async def search(self, q):
            assert q == "AAPL"
            return [{"ticker": "AAPL", "name": "APPLE INC", "currency": "USD"}]

    monkeypatch.setattr(quotes, "get_provider", lambda: P())
    r = await client.get("/investments/symbol-search", params={"q": "AAPL"})
    assert r.status_code == 200
    assert r.json() == [{"ticker": "AAPL", "name": "APPLE INC", "currency": "USD"}]


async def test_symbol_search_no_provider(client, session, monkeypatch):
    """Test that /investments/symbol-search returns [] when no provider is configured."""
    monkeypatch.setattr(quotes, "get_provider", lambda: None)
    r = await client.get("/investments/symbol-search", params={"q": "AAPL"})
    assert r.status_code == 200 and r.json() == []


def _fake_fx(monkeypatch):
    async def fake(amount, currency, on):
        return amount, Decimal(1)

    monkeypatch.setattr(fx, "to_eur_minor", fake)


async def test_crud_investment(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "cs_cases", "name": "CS cases",
        "currency": "USD", "cost_minor": 95300, "value_minor": 92729,
    })
    assert r.status_code == 201
    iid = r.json()["id"]

    assert (await client.get("/investments")).json()[0]["name"] == "CS cases"

    r = await client.patch(f"/investments/{iid}", json={"value_minor": 90000})
    assert r.json()["value_minor"] == 90000

    assert (await client.delete(f"/investments/{iid}")).status_code == 204
    assert (await client.get("/investments")).json() == []


async def test_price_source_inferred_from_kind(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "stock", "name": "Apple", "currency": "USD",
        "ticker": "AAPL", "quantity": "2",
    })
    assert r.status_code == 201
    assert r.json()["price_source"] == "auto"

    r2 = await client.post("/investments", json={
        "kind": "other", "name": "Gold", "currency": "USD", "value_minor": 10000,
    })
    assert r2.status_code == 201
    assert r2.json()["price_source"] == "manual"
    # price_source в теле запроса игнорируется — сервер сам выводит его из kind.
    r3 = await client.post("/investments", json={
        "kind": "other", "name": "Gold2", "currency": "USD",
        "price_source": "auto", "value_minor": 10000,
    })
    assert r3.status_code == 201
    assert r3.json()["price_source"] == "manual"


async def test_manual_value_change_writes_log(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "cs_cases", "name": "CS cases", "currency": "USD",
        "cost_minor": 95300, "value_minor": 92729,
    })
    iid = r.json()["id"]
    logs = (await session.scalars(select(InvestmentValueLog))).all()
    assert len(logs) == 1
    assert logs[0].value_minor == 92729 and logs[0].value_base_minor == 92729
    assert logs[0].cost_base_minor == 95300

    await client.patch(f"/investments/{iid}", json={"value_minor": 90000})
    logs = (await session.scalars(select(InvestmentValueLog))).all()
    assert len(logs) == 2
    assert logs[-1].value_minor == 90000
    assert logs[-1].cost_base_minor == 95300


async def test_quantity_serialized_as_number(client, session, monkeypatch):
    # Wire-контракт фронта: quantity — JSON-число, не строка (Pydantic v2 по
    # умолчанию отдаёт Decimal строкой "3.5" — ловим регрессию field_serializer).
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "stock", "name": "Apple", "currency": "USD",
        "ticker": "AAPL", "quantity": "3.5",
    })
    assert r.status_code == 201

    body = (await client.get("/investments")).json()
    q = body[0]["quantity"]
    assert not isinstance(q, str)
    assert isinstance(q, float) and q == 3.5


async def test_non_stock_nulls_ticker_and_quantity(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "other", "name": "Gold", "currency": "USD",
        "ticker": "XAU", "quantity": "5", "value_minor": 10000,
    })
    assert r.status_code == 201
    body = r.json()
    assert body["ticker"] is None and body["quantity"] is None


async def test_log_skipped_when_fx_unavailable(client, session, monkeypatch):
    # Курс недоступен → запрос не роняется, но строка истории не пишется.
    async def boom(amount, currency, on):
        raise fx.FxUnavailable("НБУ недоступен")

    monkeypatch.setattr(fx, "to_eur_minor", boom)

    r = await client.post("/investments", json={
        "kind": "cs_cases", "name": "CS cases", "currency": "USD",
        "cost_minor": 95300, "value_minor": 92729,
    })
    assert r.status_code == 201
    iid = r.json()["id"]
    assert r.json()["value_minor"] == 92729
    assert (await session.scalars(select(InvestmentValueLog))).all() == []

    r = await client.patch(f"/investments/{iid}", json={"value_minor": 90000})
    assert r.status_code == 200 and r.json()["value_minor"] == 90000
    assert (await session.scalars(select(InvestmentValueLog))).all() == []


async def test_stock_requires_ticker_and_quantity(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "stock", "name": "No ticker", "currency": "USD",
    })
    assert r.status_code == 400

    r2 = await client.post("/investments", json={
        "kind": "stock", "name": "No qty", "currency": "USD", "ticker": "TSLA",
    })
    assert r2.status_code == 400


async def test_unknown_kind_rejected(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    r = await client.post("/investments", json={
        "kind": "bogus", "name": "X", "currency": "USD",
    })
    assert r.status_code == 400


async def test_patch_not_found(client, session):
    import uuid

    r = await client.patch(f"/investments/{uuid.uuid4()}", json={"note": "x"})
    assert r.status_code == 404


async def test_delete_not_found(client, session):
    import uuid

    r = await client.delete(f"/investments/{uuid.uuid4()}")
    assert r.status_code == 404


async def test_import_cases(client, session):
    payload = {"rows": [{"name": "Fracture Case", "priceBuy": 0.75, "quantity": 387},
                         {"name": "Clutch Case", "priceBuy": 1, "quantity": 108}], "currency": "USD"}
    r = await client.post("/investments/import-cases", json=payload)
    assert r.status_code == 200
    inv = (await client.get("/investments")).json()[0]
    assert inv["kind"] == "cs_cases" and inv["cost_minor"] == round((0.75 * 387 + 1 * 108) * 100)


async def test_import_cases_empty_rows_rejected(client, session):
    # Пустой массив rows валиден по типам, но бессмыслен → 422 (Field min_length=1),
    # а не 500 из-за sum() по пустому генератору.
    r = await client.post("/investments/import-cases", json={"rows": [], "currency": "USD"})
    assert r.status_code == 422


async def test_import_cases_upserts_same_position(client, session, monkeypatch):
    _fake_fx(monkeypatch)
    # Уже есть позиция cs_cases с заданной текущей стоимостью (value_minor).
    r = await client.post("/investments", json={
        "kind": "cs_cases", "name": "CS cases", "currency": "USD",
        "cost_minor": 1000, "value_minor": 92729,
    })
    iid = r.json()["id"]

    payload = {"rows": [{"name": "Fracture Case", "priceBuy": 0.75, "quantity": 387},
                         {"name": "Clutch Case", "priceBuy": 1, "quantity": 108}], "currency": "USD"}
    r2 = await client.post("/investments/import-cases", json=payload)
    assert r2.status_code == 200

    rows = (await client.get("/investments")).json()
    assert len(rows) == 1
    inv = rows[0]
    assert inv["id"] == iid
    assert inv["cost_minor"] == round((0.75 * 387 + 1 * 108) * 100)
    assert inv["value_minor"] == 92729
