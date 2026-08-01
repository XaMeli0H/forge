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
    r = await client.get("/summary?display=USD")  # USD не поддерживается в срезе 1
    assert r.status_code == 503
    assert "курс недоступен" in r.json()["detail"]
