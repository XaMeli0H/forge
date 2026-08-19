"""Долги в /summary складываются через курс, а не сырыми минорами.

Гривневый долг на 4 500 ₴ — это не 4 500 €. Без конвертации итог «мне
должны» раздувался в десятки раз, и Пульт расходился с метрикой долгов,
которая курс учитывает.
"""
from datetime import date
from decimal import Decimal

from app import fx
from app.models import Debt


def _rate(value: str):
    async def fake(d: date) -> Decimal:
        return Decimal(value)
    return fake


async def _debt(session, *, currency: str, amount: int, direction: str = "lent") -> Debt:
    d = Debt(direction=direction, counterparty="Рома", amount_minor=amount,
             currency=currency, issued_at=date(2026, 8, 1), status="open")
    session.add(d)
    await session.commit()
    return d


async def test_lent_debts_in_different_currencies_are_converted(
    client, session, monkeypatch,
) -> None:
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", _rate("45.00"))
    fx._cache.clear()
    await _debt(session, currency="EUR", amount=15000)      # 150 €
    await _debt(session, currency="UAH", amount=450000)      # 4 500 ₴ = 100 €

    body = (await client.get("/summary")).json()

    assert body["debts"]["lent_open_minor"] == 25000         # 150 € + 100 €


async def test_borrowed_debts_are_converted_too(client, session, monkeypatch) -> None:
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", _rate("45.00"))
    fx._cache.clear()
    await _debt(session, currency="UAH", amount=450000, direction="borrowed")

    body = (await client.get("/summary")).json()

    assert body["debts"]["borrowed_open_minor"] == 10000


async def test_eur_only_debts_need_no_rate(client, session, monkeypatch) -> None:
    """EUR не должен ходить в сеть за курсом — иначе лежащий НБУ ронял бы Пульт."""
    def boom(d: date):
        raise AssertionError("курс для EUR запрашиваться не должен")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", boom)
    fx._cache.clear()
    await _debt(session, currency="EUR", amount=15000)

    body = (await client.get("/summary")).json()

    assert body["debts"]["lent_open_minor"] == 15000


async def test_unavailable_rate_degrades_partially(client, session, monkeypatch) -> None:
    """НБУ лёг — /summary не падает: гривневый долг исключается из суммы,
    а фронту сигналим флагом, как это уже сделано для инвестиций."""
    async def boom(d: date) -> Decimal:
        raise fx.FxUnavailable("НБУ недоступен")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", boom)
    fx._cache.clear()
    await _debt(session, currency="EUR", amount=15000)
    await _debt(session, currency="UAH", amount=450000)

    r = await client.get("/summary")

    assert r.status_code == 200
    assert r.json()["debts"]["lent_open_minor"] == 15000
    assert r.json()["debts"]["fx_partial"] is True


async def test_unconvertible_debt_still_counts_as_overdue(
    client, session, monkeypatch,
) -> None:
    """Просрочка от курса не зависит. Выкидывать долг целиком означало бы
    сказать «просрочек нет» ровно тогда, когда они есть."""
    async def boom(d: date) -> Decimal:
        raise fx.FxUnavailable("НБУ недоступен")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", boom)
    fx._cache.clear()
    d = await _debt(session, currency="UAH", amount=450000)
    d.due_date = date(2020, 1, 1)          # заведомо просрочен
    await session.commit()

    body = (await client.get("/summary")).json()["debts"]

    assert body["lent_open_minor"] == 0        # в сумму не попал — курса нет
    assert body["overdue_count"] == 1          # но просрочку видно
    assert body["next_due"]["counterparty"] == "Рома"


async def test_repaid_part_is_subtracted_before_conversion(
    client, session, monkeypatch,
) -> None:
    """Гасить надо в валюте долга, а конвертировать уже остаток."""
    from datetime import datetime, timezone

    from app.models import Account, Transaction

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", _rate("45.00"))
    fx._cache.clear()
    acc = Account(name="Монобанк", currency="UAH", kind="bank")
    session.add(acc)
    await session.commit()
    d = await _debt(session, currency="UAH", amount=450000)
    session.add(Transaction(
        account_id=acc.id, amount_minor=225000, currency="UAH", amount_base_minor=5000,
        occurred_at=datetime(2026, 8, 5, tzinfo=timezone.utc), merchant="возврат",
        source="manual", kind="debt", debt_id=d.id))
    await session.commit()

    body = (await client.get("/summary")).json()

    assert body["debts"]["lent_open_minor"] == 5000          # 2 250 ₴ = 50 €
