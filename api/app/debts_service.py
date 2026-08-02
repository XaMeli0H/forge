from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Debt, Transaction


async def repaid(s: AsyncSession, debt: Debt) -> int:
    sign = Transaction.amount_minor > 0 if debt.direction == "lent" else Transaction.amount_minor < 0
    val = await s.scalar(select(func.coalesce(func.sum(func.abs(Transaction.amount_minor)), 0))
                         .where(Transaction.debt_id == debt.id, sign))
    return int(val)


async def autoclose(s: AsyncSession, debt: Debt) -> None:
    if debt.status == "open" and await repaid(s, debt) >= debt.amount_minor:
        debt.status = "closed"
