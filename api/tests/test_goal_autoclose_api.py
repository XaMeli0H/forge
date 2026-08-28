"""Финансовая цель закрывается сама, когда деньги накоплены.

Связь односторонняя и намеренно: накопленное тратится на саму покупку, и
цель, открывающаяся обратно от списания, была бы вечно недостигнутой.
"""
from datetime import datetime, timezone

from app.models import Account, Transaction

BODY = {"title": "Камера", "year_vision": "снимать своё"}


async def _pocket(session, balance_minor: int = 0) -> str:
    bank = Account(name="C24", currency="EUR")
    session.add(bank)
    await session.flush()
    p = Account(name="Sparen", currency="EUR", kind="pocket", parent_account_id=bank.id)
    session.add(p)
    await session.flush()
    if balance_minor:
        session.add(Transaction(
            account_id=p.id, amount_minor=balance_minor, currency="EUR",
            amount_base_minor=balance_minor, occurred_at=datetime.now(timezone.utc),
            source="manual", kind="transfer"))
    await session.commit()
    return str(p.id)


async def _goal(client, **extra) -> dict:
    r = await client.post("/goals", json={**BODY, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def _deposit(client, pocket_id: str, amount_minor: int) -> None:
    r = await client.post("/transactions", json={
        "account_id": pocket_id, "amount_minor": amount_minor,
        "occurred_at": datetime.now(timezone.utc).isoformat()})
    assert r.status_code == 201, r.text


async def _status(client, goal_id: str) -> str:
    return (await client.get(f"/goals/{goal_id}")).json()["status"]


async def test_deposit_that_covers_the_target_closes_the_goal(client, session):
    pid = await _pocket(session, 30000)
    g = await _goal(client, target_minor=50000, pocket_id=pid)
    assert g["status"] == "active"

    await _deposit(client, pid, 20000)
    assert await _status(client, g["id"]) == "done"


async def test_deposit_short_of_the_target_leaves_the_goal_open(client, session):
    pid = await _pocket(session, 30000)
    g = await _goal(client, target_minor=50000, pocket_id=pid)

    await _deposit(client, pid, 19999)
    assert await _status(client, g["id"]) == "active"


async def test_spending_the_money_does_not_reopen_the_goal(client, session):
    """Ради этого цель и копилась: покупка обнуляет копилку, но цель достигнута."""
    pid = await _pocket(session, 50000)
    g = await _goal(client, target_minor=50000, pocket_id=pid)
    await _deposit(client, pid, 1)          # любое движение по счёту запускает проверку
    assert await _status(client, g["id"]) == "done"

    await _deposit(client, pid, -50001)
    assert await _status(client, g["id"]) == "done"


async def test_goal_without_a_money_target_is_untouched(client, session):
    """У цели-«полумарафона» суммы нет — движение денег её закрывать не должно."""
    pid = await _pocket(session)
    g = await _goal(client, pocket_id=pid)

    await _deposit(client, pid, 100000)
    assert await _status(client, g["id"]) == "active"


async def test_manual_goal_closes_when_its_saved_amount_covers_the_target(client, session):
    """Без копилки накопленное вводится руками — правило то же."""
    g = await _goal(client, target_minor=50000)
    r = await client.patch(f"/goals/{g['id']}", json={"saved_minor": 50000})
    assert r.status_code == 200, r.text
    assert await _status(client, g["id"]) == "done"


async def test_reaching_the_target_by_lowering_it_closes_the_goal(client, session):
    """Сумму цели пересмотрели вниз до уже накопленного — цель достигнута."""
    pid = await _pocket(session, 40000)
    g = await _goal(client, target_minor=100000, pocket_id=pid)
    await client.patch(f"/goals/{g['id']}", json={"target_minor": 40000})
    assert await _status(client, g["id"]) == "done"


async def test_deleting_a_deposit_does_not_reopen_a_closed_goal(client, session):
    pid = await _pocket(session, 50000)
    g = await _goal(client, target_minor=50000, pocket_id=pid)
    await _deposit(client, pid, 1)
    assert await _status(client, g["id"]) == "done"

    tx = (await client.get("/transactions", params={"account_id": pid})).json()
    await client.delete(f"/transactions/{tx[0]['id']}")
    assert await _status(client, g["id"]) == "done"


async def test_pocket_calibration_closes_the_goal(client, session):
    """Копилку выравнивают по факту («Калибровка») — это тоже приход денег."""
    pid = await _pocket(session, 10000)
    g = await _goal(client, target_minor=50000, pocket_id=pid)

    r = await client.post(f"/pockets/{pid}/adjust", json={"actual_balance_minor": 50000})
    assert r.status_code == 200, r.text
    assert await _status(client, g["id"]) == "done"


async def test_another_goal_is_closed_too_even_if_its_pocket_did_not_move(client, session):
    """Проверка идёт по всем целям, а не только по задетой копилке: пропущенный
    вызов в каком-нибудь сценарии тогда лишь откладывает закрытие, а не отменяет.
    """
    quiet = await _pocket(session, 70000)
    noisy = await _pocket(session, 0)
    stale = await _goal(client, target_minor=70000, pocket_id=quiet)

    await _deposit(client, noisy, 100)
    assert await _status(client, stale["id"]) == "done"
