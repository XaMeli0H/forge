"""Калибровка остатков: подгоняем баланс счёта под фактический.

Разница закрывается служебной операцией `kind="transfer"` — калибровка не
трата и не доход, поэтому в «потрачено» она попадать не должна.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import fx
from app.models import Account, Transaction

MERCHANT = "Калибровка"


async def balance(s: AsyncSession, account_id: uuid.UUID) -> int:
    return int(await s.scalar(select(func.coalesce(func.sum(Transaction.amount_minor), 0))
                              .where(Transaction.account_id == account_id)))


async def apply(s: AsyncSession, account: Account, actual_minor: int) -> int:
    """Добавляет корректирующую операцию и возвращает её сумму (0 — если сходится).

    Не коммитит: вызывающий решает, где границы транзакции.
    """
    delta = actual_minor - await balance(s, account.id)
    if delta:
        at = datetime.now(timezone.utc)
        base, rate = await fx.to_eur_minor(delta, account.currency, at.date())
        s.add(Transaction(
            account_id=account.id, amount_minor=delta, currency=account.currency,
            amount_base_minor=base, fx_rate=rate, occurred_at=at,
            merchant=MERCHANT, source="manual", kind="transfer"))
    return delta
