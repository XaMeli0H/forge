from datetime import datetime, timezone

from app.models import Account, Transaction


async def _tx(session, acc, amount: int, **kw) -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR",
        amount_base_minor=amount, occurred_at=datetime.now(timezone.utc),
        source="manual", **kw)
    session.add(t)
    await session.flush()
    return t


async def test_compensation_reduces_spent(client, session) -> None:
    """Клубный сценарий: 18 + 30 + 45 потрачено, 40 вернул друг → «потрачено» 53."""
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    anchor = await _tx(session, acc, -4500)
    await _tx(session, acc, -3000)
    await _tx(session, acc, -1800)
    await session.commit()

    spent = (await client.get("/summary")).json()["month"]["spent_base_minor"]
    assert spent == -9300

    comp = await _tx(session, acc, 4000)
    await session.commit()
    # пока это обычный приход — на «потрачено» не влияет
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -9300

    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 200
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -5300


async def test_plain_income_does_not_reduce_spent(client, session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    await _tx(session, acc, -5000)
    await _tx(session, acc, 20000)     # зарплата — не компенсация
    await session.commit()
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -5000
