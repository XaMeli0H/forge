"""API-тесты для GET /series (Task 5.3) — обобщённый роутер поверх series_service."""
from datetime import date, datetime, timezone

from app.models import Account, Investment, InvestmentValueLog, Transaction


async def _mk_tx(session, acc, amount: int, occurred: date) -> None:
    session.add(Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=datetime(occurred.year, occurred.month, occurred.day, 12, tzinfo=timezone.utc),
        source="manual", kind="regular",
    ))


async def _mk_log(
    session, inv, value_base_minor: int, at: date, cost_base_minor: int = 0,
) -> None:
    session.add(InvestmentValueLog(
        investment_id=inv.id,
        at=datetime(at.year, at.month, at.day, 12, tzinfo=timezone.utc),
        value_minor=value_base_minor, cost_minor=0, value_base_minor=value_base_minor,
        cost_base_minor=cost_base_minor,
    ))


async def test_series_capital_1m(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    await _mk_tx(session, a, 100000, date(2026, 7, 1))
    await session.commit()

    r = await client.get("/series?entity=capital&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list)
    assert len(body) > 0
    for point in body:
        assert set(point.keys()) == {"at", "value_base_minor"}
        assert isinstance(point["at"], str)
        # ISO date string
        date.fromisoformat(point["at"])
    assert body[0]["at"] == "2026-06-29"
    assert body[-1]["at"] == "2026-07-29"
    assert body[-1]["value_base_minor"] == 100000


async def test_series_account_filters_by_account(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    b = Account(name="N26", currency="EUR")
    session.add_all([a, b])
    await session.flush()
    await _mk_tx(session, a, 100000, date(2026, 7, 1))
    await _mk_tx(session, b, 999999, date(2026, 7, 1))
    await session.commit()

    r = await client.get(f"/series?entity=account:{a.id}&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert body[-1]["value_base_minor"] == 100000  # только счёт a, не b


async def test_series_investments_uses_log(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=1)
    session.add(inv)
    await session.flush()
    await _mk_log(session, inv, 50000, date(2026, 7, 10))
    await session.commit()

    r = await client.get("/series?entity=investments&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert body[-1]["value_base_minor"] == 50000


async def test_series_investment_single_position(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=1)
    session.add(inv)
    await session.flush()
    await _mk_log(session, inv, 42000, date(2026, 7, 10))
    await session.commit()

    r = await client.get(f"/series?entity=investment:{inv.id}&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert body[-1]["value_base_minor"] == 42000


async def test_series_pocket_is_account_series(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    from app.pockets import get_or_create
    parent = Account(name="C24", currency="EUR")
    session.add(parent)
    await session.flush()
    pocket = await get_or_create(session, parent.id, "Sparen")
    await _mk_tx(session, pocket, 30000, date(2026, 7, 5))
    await session.commit()

    r = await client.get(f"/series?entity=pocket:{pocket.id}&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert body[-1]["value_base_minor"] == 30000


async def test_series_all_period_uses_earliest_data_date(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    await _mk_tx(session, a, 100000, date(2020, 1, 15))
    await session.commit()

    r = await client.get("/series?entity=capital&period=all")
    assert r.status_code == 200
    body = r.json()
    assert body[0]["at"] == "2020-01-15"
    assert body[-1]["at"] == "2026-07-29"


async def test_series_unknown_entity_is_4xx(client, session) -> None:
    r = await client.get("/series?entity=nonsense&period=1m")
    assert 400 <= r.status_code < 500


async def test_series_bad_uuid_in_entity_is_4xx(client, session) -> None:
    r = await client.get("/series?entity=account:not-a-uuid&period=1m")
    assert 400 <= r.status_code < 500


async def test_series_unknown_period_is_4xx(client, session) -> None:
    r = await client.get("/series?entity=capital&period=nonsense")
    assert 400 <= r.status_code < 500


async def test_series_absolute_month(client, session, monkeypatch) -> None:
    """Task 5.4: period=month:YYYY-MM — точки строго внутри указанного месяца."""
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 8, 7, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    await _mk_tx(session, a, 100000, date(2026, 7, 5))
    await session.commit()

    r = await client.get("/series?entity=capital&period=month:2026-07")
    assert r.status_code == 200
    body = r.json()
    assert len(body) > 0
    for point in body:
        d = date.fromisoformat(point["at"])
        assert d.year == 2026 and d.month == 7
    assert body[0]["at"] == "2026-07-01"
    assert body[-1]["at"] == "2026-07-31"
    assert body[-1]["value_base_minor"] == 100000


async def test_series_absolute_month_bad_format_is_422(client, session) -> None:
    r = await client.get("/series?entity=capital&period=month:bad")
    assert r.status_code == 422


# --- cost_base_minor в /series (Task 6.2) ----------------------------------------------

async def test_series_investments_includes_cost_base_minor(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=1)
    session.add(inv)
    await session.flush()
    await _mk_log(session, inv, 50000, date(2026, 7, 10), cost_base_minor=40000)
    await session.commit()

    r = await client.get("/series?entity=investments&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert len(body) > 0
    for point in body:
        assert set(point.keys()) == {"at", "value_base_minor", "cost_base_minor"}
    assert body[-1]["value_base_minor"] == 50000
    assert body[-1]["cost_base_minor"] == 40000


async def test_series_investment_single_position_includes_cost_base_minor(
    client, session, monkeypatch,
) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=1)
    session.add(inv)
    await session.flush()
    await _mk_log(session, inv, 42000, date(2026, 7, 10), cost_base_minor=35000)
    await session.commit()

    r = await client.get(f"/series?entity=investment:{inv.id}&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert len(body) > 0
    for point in body:
        assert set(point.keys()) == {"at", "value_base_minor", "cost_base_minor"}
    assert body[-1]["value_base_minor"] == 42000
    assert body[-1]["cost_base_minor"] == 35000


async def test_series_capital_has_no_cost_base_minor(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    await _mk_tx(session, a, 100000, date(2026, 7, 1))
    await session.commit()

    r = await client.get("/series?entity=capital&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert len(body) > 0
    for point in body:
        assert "cost_base_minor" not in point


async def test_series_account_has_no_cost_base_minor(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    await _mk_tx(session, a, 100000, date(2026, 7, 1))
    await session.commit()

    r = await client.get(f"/series?entity=account:{a.id}&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert len(body) > 0
    for point in body:
        assert "cost_base_minor" not in point


async def test_series_pocket_has_no_cost_base_minor(client, session, monkeypatch) -> None:
    import app.routers.series as sr
    monkeypatch.setattr(sr, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    from app.pockets import get_or_create
    parent = Account(name="C24", currency="EUR")
    session.add(parent)
    await session.flush()
    pocket = await get_or_create(session, parent.id, "Sparen")
    await _mk_tx(session, pocket, 30000, date(2026, 7, 5))
    await session.commit()

    r = await client.get(f"/series?entity=pocket:{pocket.id}&period=1m")
    assert r.status_code == 200
    body = r.json()
    assert len(body) > 0
    for point in body:
        assert "cost_base_minor" not in point
