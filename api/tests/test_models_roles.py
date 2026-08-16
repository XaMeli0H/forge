from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Account, Transaction


async def _tx(session, account_id, amount: int, **kw) -> Transaction:
    t = Transaction(
        account_id=account_id, amount_minor=amount, currency="EUR",
        amount_base_minor=amount, occurred_at=datetime.now(timezone.utc),
        source="manual", **kw)
    session.add(t)
    await session.flush()
    return t


async def test_compensation_points_at_anchor(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    anchor = await _tx(session, acc.id, -4500)
    comp = await _tx(session, acc.id, 4000, kind="compensation",
                     offsets_transaction_id=anchor.id)
    await session.commit()

    got = await session.scalar(
        select(Transaction).where(Transaction.kind == "compensation"))
    assert got.offsets_transaction_id == anchor.id
    assert comp.kind == "compensation"


async def test_offsets_is_nullable_by_default(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    t = await _tx(session, acc.id, -100)
    await session.commit()
    assert t.offsets_transaction_id is None
    assert t.kind == "regular"


async def test_deleting_anchor_keeps_compensation(session) -> None:
    """ON DELETE SET NULL: удаление траты не должно ронять компенсацию. Категория
    у неё скопирована, поэтому из статистики она вычитается по-прежнему."""
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    anchor = await _tx(session, acc.id, -4500)
    comp = await _tx(session, acc.id, 4000, kind="compensation",
                     offsets_transaction_id=anchor.id)
    await session.commit()
    comp_id = comp.id

    await session.delete(anchor)
    await session.commit()
    session.expire_all()

    got = await session.get(Transaction, comp_id)
    assert got is not None
    assert got.kind == "compensation"
    assert got.offsets_transaction_id is None
