from datetime import datetime, timezone
from decimal import Decimal

from app.models import Account, Transaction


async def test_summary(client, session, monkeypatch) -> None:
    import app.routers.summary as sm
    monkeypatch.setattr(sm, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()

    def tx(minor, day, month=7):
        return Transaction(
            account_id=a.id, amount_minor=minor, currency="EUR", amount_base_minor=minor,
            occurred_at=datetime(2026, month, day, 12, tzinfo=timezone.utc), source="manual",
        )
    session.add_all([tx(-3490, 29), tx(320000, 28), tx(-1000, 15, month=6)])
    await session.commit()

    body = (await client.get("/summary")).json()
    # Баланс — сумма ВСЕХ транзакций счёта, включая июньскую −1000 (в брифе
    # была арифметическая ошибка: июньская транзакция забыта в ожидании).
    assert body["balance_base_minor"] == 320000 - 3490 - 1000
    assert body["month"]["spent_base_minor"] == -3490
    assert body["month"]["prev_spent_base_minor"] == -1000
    assert body["accounts"][0]["balance_minor"] == 315510


async def test_summary_display_uah(client, session, monkeypatch) -> None:
    import app.routers.summary as sm
    from app import fx
    monkeypatch.setattr(sm, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    async def fake(d) -> Decimal:
        return Decimal("50.00")

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    session.add(Transaction(
        account_id=a.id, amount_minor=316510, currency="EUR", amount_base_minor=316510,
        occurred_at=datetime(2026, 7, 28, 12, tzinfo=timezone.utc), source="manual",
    ))
    await session.commit()

    body = (await client.get("/summary?display=UAH")).json()
    assert body["display"]["currency"] == "UAH"
    assert body["display"]["rate"] == "50.00"
    assert body["display"]["balance_minor"] == 316510 * 50


async def test_summary_display_unavailable(client, session) -> None:
    r = await client.get("/summary?display=GBP")  # GBP is unsupported
    assert r.status_code == 503
    assert "курс недоступен" in r.json()["detail"]


async def test_spent_ignores_transfers_and_debts(client, session, monkeypatch) -> None:
    import app.routers.summary as sm
    from datetime import datetime, timezone
    monkeypatch.setattr(sm, "_now", lambda: datetime(2026, 8, 1, tzinfo=timezone.utc))
    from app.models import Account, Transaction
    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    def tx(minor, kind):
        return Transaction(account_id=a.id, amount_minor=minor, currency="EUR",
                           amount_base_minor=minor, kind=kind, source="manual",
                           occurred_at=datetime(2026, 8, 1, 10, tzinfo=timezone.utc))
    session.add_all([tx(-1000, "regular"), tx(-5000, "transfer"), tx(-2000, "debt")])
    await session.commit()
    body = (await client.get("/summary")).json()
    assert body["month"]["spent_base_minor"] == -1000            # только regular
    assert body["balance_base_minor"] == -8000                   # баланс — всё


async def test_pockets_and_debts_blocks(client, session) -> None:
    from datetime import date, timedelta
    from app.models import Account, Debt, Transaction
    from app.pockets import UNATTRIBUTED, get_or_create
    from datetime import datetime, timezone
    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    sp = await get_or_create(session, a.id, "Sparen")
    await get_or_create(session, a.id, UNATTRIBUTED)          # нулевой баланс — не попадёт в items
    session.add(Transaction(account_id=sp.id, amount_minor=80000, currency="EUR",
                            amount_base_minor=80000, kind="transfer", source="manual",
                            occurred_at=datetime(2026, 7, 1, tzinfo=timezone.utc)))
    # due_date на 5 дней в прошлом — заведомо < today даже с учётом расхождения
    # локального дня и UTC-дня (overdue считается по _now().date(), т.е. UTC);
    # -1 день у границы полуночи мог совпасть с today_UTC и ронять тест (флейк).
    session.add(Debt(direction="lent", counterparty="Макс", amount_minor=20000, currency="EUR",
                     issued_at=date(2026, 7, 1), due_date=date.today() - timedelta(days=5)))
    await session.commit()
    b = (await client.get("/summary")).json()
    assert b["pockets"]["total_minor"] == 80000
    assert b["pockets"]["items"] == [{
        "id": str(sp.id), "name": "Sparen", "balance_minor": 80000, "target_minor": None,
    }]
    assert b["debts"]["lent_open_minor"] == 20000
    assert b["debts"]["overdue_count"] == 1
    assert b["debts"]["next_due"]["counterparty"] == "Макс"


async def test_summary_investments_active_usd(client, session, monkeypatch) -> None:
    import app.routers.summary as sm
    from app.models import Investment

    async def fake_fx(amount, currency, on):
        assert currency == "USD"
        return amount * 2, Decimal("0.5")

    monkeypatch.setattr(sm.fx, "to_eur_minor", fake_fx)

    session.add(Investment(
        kind="stock", name="Apple", currency="USD", ticker="AAPL",
        cost_minor=10000, value_minor=15000,
    ))
    await session.commit()

    body = (await client.get("/summary")).json()
    assert body["investments"] == {
        "cost_base_minor": 20000, "value_base_minor": 30000, "count": 1,
    }


async def test_summary_investments_ignores_inactive(client, session, monkeypatch) -> None:
    import app.routers.summary as sm
    from app.models import Investment

    async def fake_fx(amount, currency, on):
        return amount, Decimal(1)

    monkeypatch.setattr(sm.fx, "to_eur_minor", fake_fx)

    session.add(Investment(
        kind="stock", name="Apple", currency="USD", ticker="AAPL",
        cost_minor=10000, value_minor=15000, is_active=False,
    ))
    await session.commit()

    body = (await client.get("/summary")).json()
    assert body["investments"] == {"cost_base_minor": 0, "value_base_minor": 0, "count": 0}


async def test_summary_investments_empty(client, session) -> None:
    body = (await client.get("/summary")).json()
    assert body["investments"] == {"cost_base_minor": 0, "value_base_minor": 0, "count": 0}


async def test_summary_investments_fx_unavailable_partial(client, session, monkeypatch) -> None:
    """НБУ лёг для USD (не-EUR валюта) — /summary не падает в 503, отдаёт
    частичный результат: EUR-позиция посчитана, USD пропущена, count — по
    всем активным позициям, есть флаг fx_partial."""
    import app.routers.summary as sm
    from app import fx
    from app.models import Investment

    async def fake_fx(amount, currency, on):
        if currency == "EUR":
            return amount, Decimal(1)
        raise fx.FxUnavailable("НБУ недоступен")

    monkeypatch.setattr(sm.fx, "to_eur_minor", fake_fx)

    session.add_all([
        Investment(kind="stock", name="Apple", currency="USD", ticker="AAPL",
                   cost_minor=10000, value_minor=15000),
        Investment(kind="stock", name="SAP", currency="EUR", ticker="SAP",
                   cost_minor=5000, value_minor=6000),
    ])
    await session.commit()

    r = await client.get("/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["investments"]["fx_partial"] is True
    # только EUR-позиция учтена в сумме — USD пропущена, а не уронила запрос
    assert body["investments"]["cost_base_minor"] == 5000
    assert body["investments"]["value_base_minor"] == 6000
    # count — по всем активным позициям, включая не-сконвертированную USD
    assert body["investments"]["count"] == 2


async def test_summary_investments_no_fx_partial_when_all_eur(client, session) -> None:
    """Все позиции в EUR (или fx всегда успешен) — флага fx_partial нет,
    поведение как раньше."""
    from app.models import Investment

    session.add(Investment(kind="stock", name="SAP", currency="EUR", ticker="SAP",
                            cost_minor=5000, value_minor=6000))
    await session.commit()

    body = (await client.get("/summary")).json()
    assert "fx_partial" not in body["investments"]
    assert body["investments"] == {
        "cost_base_minor": 5000, "value_base_minor": 6000, "count": 1,
    }


async def test_pockets_unattributed_last_when_nonzero(client, session) -> None:
    """__unattributed__ с ненулевым балансом попадает в items последним, под
    человекопонятным именем — иначе брифовая сортировка «обычные, потом
    неразобранное» непроверяема."""
    from datetime import datetime, timezone
    from app.models import Account, Transaction
    from app.pockets import UNATTRIBUTED, get_or_create
    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    sp = await get_or_create(session, a.id, "Sparen")
    un = await get_or_create(session, a.id, UNATTRIBUTED)
    session.add(Transaction(account_id=sp.id, amount_minor=80000, currency="EUR",
                            amount_base_minor=80000, kind="transfer", source="manual",
                            occurred_at=datetime(2026, 7, 1, tzinfo=timezone.utc)))
    session.add(Transaction(account_id=un.id, amount_minor=5000, currency="EUR",
                            amount_base_minor=5000, kind="transfer", source="csv_c24",
                            occurred_at=datetime(2026, 7, 2, tzinfo=timezone.utc)))
    await session.commit()
    b = (await client.get("/summary")).json()
    assert b["pockets"]["total_minor"] == 85000
    assert [i["name"] for i in b["pockets"]["items"]] == ["Sparen", "Не распределено"]
    assert b["pockets"]["items"][-1]["balance_minor"] == 5000
