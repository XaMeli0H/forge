"""Разрез трат по категориям.

Определение «потрачено» здесь одно на всё приложение — им же считает
`/summary`, иначе цифра на Пульте разошлась бы с разрезом по категориям.
"""
import calendar
import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Transaction


def spent_expr():
    """Обычные расходы; компенсации гасят трату своей категории, поэтому
    входят со своим (положительным) знаком. Переводы между своими счетами и
    долговые проводки тратами не являются."""
    return case(
        (and_(Transaction.amount_base_minor < 0, Transaction.kind == "regular"),
         Transaction.amount_base_minor),
        (Transaction.kind == "compensation", Transaction.amount_base_minor),
        else_=0)


def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    """[начало месяца, начало следующего) в UTC."""
    start = date(year, month, 1)
    last = calendar.monthrange(year, month)[1]
    return (datetime.combine(start, time.min, timezone.utc),
            datetime.combine(start.replace(day=last), time.max, timezone.utc))


async def by_category(
    s: AsyncSession, since: datetime, until: datetime,
) -> dict[uuid.UUID | None, int]:
    rows = (await s.execute(
        select(Transaction.category_id, func.coalesce(func.sum(spent_expr()), 0))
        .where(Transaction.occurred_at >= since, Transaction.occurred_at <= until)
        .group_by(Transaction.category_id)
    )).all()
    # Нули отбрасываем: категория, где траты и компенсации сошлись в ноль,
    # в списке только шумит.
    return {cid: int(total) for cid, total in rows if total}
