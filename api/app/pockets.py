import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Transaction

UNATTRIBUTED = "__unattributed__"


async def get_or_create(s: AsyncSession, parent_id: uuid.UUID, name: str) -> Account:
    p = await s.scalar(select(Account).where(
        Account.kind == "pocket", Account.parent_account_id == parent_id, Account.name == name))
    if p:
        return p
    parent = await s.get(Account, parent_id)
    p = Account(name=name, currency=parent.currency, kind="pocket", parent_account_id=parent_id)
    s.add(p)
    await s.flush()
    return p


async def with_balances(s: AsyncSession) -> list[dict]:
    """Копилки с балансами. `__unattributed__` — служебная копилка очереди
    атрибуции: если её баланс нулевой, в списке она не нужна (нечего решать);
    если ненулевой — идёт последней под понятным пользователю именем."""
    rows = (await s.execute(
        select(Account, func.coalesce(func.sum(Transaction.amount_minor), 0))
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.kind == "pocket", Account.is_active)
        .group_by(Account.id).order_by(Account.name)
    )).all()
    items: list[dict] = []
    unattributed: dict | None = None
    for a, b in rows:
        bal = int(b)
        if a.name == UNATTRIBUTED:
            if bal != 0:
                unattributed = {"id": str(a.id), "name": "Не распределено",
                                 "balance_minor": bal, "target_minor": a.target_minor}
            continue
        items.append({"id": str(a.id), "name": a.name, "balance_minor": bal,
                      "target_minor": a.target_minor})
    if unattributed:
        items.append(unattributed)
    return items
