"""Серии накопительного баланса из транзакций (running-sum по датам).

Баланс на дату D для счёта = сумма `amount_base_minor` всех его транзакций с
`occurred_at <= конец дня D (UTC)`. Общий по счетам = то же без фильтра по
account_id (сумма ВСЕХ транзакций). Копилка — это тоже `Account`, поэтому
для неё используется тот же `account_series` — отдельной функции не нужно.

Инвестиционная часть капитала добавляется отдельным сервисом (задача 5.2).
"""
import calendar
import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Transaction

_STEPS = {"day", "week", "month"}


def _end_of_day(d: date) -> datetime:
    return datetime.combine(d, time.max, timezone.utc)


def _add_month(d: date) -> date:
    """Календарный шаг на месяц вперёд; день клампится к концу месяца (31.01 → 28/29.02)."""
    year = d.year + d.month // 12
    month = d.month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _step_forward(d: date, step: str) -> date:
    if step == "day":
        return d + timedelta(days=1)
    if step == "week":
        return d + timedelta(days=7)
    if step == "month":
        return _add_month(d)
    raise ValueError(f"неизвестный шаг: {step!r}")


def _date_grid(since: date, until: date, step: str) -> list[date]:
    """Даты от `since` до `until` включительно с шагом `step`.

    Для day/week шаг постоянный; для month — по календарным месяцам.
    Последняя точка сетки всегда равна `until` (даже если шаг на неё не попадает
    ровно), первая — всегда `since`.
    """
    if step not in _STEPS:
        raise ValueError(f"неизвестный шаг: {step!r}")
    if since > until:
        raise ValueError("since должен быть <= until")
    if since == until:
        return [since]

    points = [since]
    cur = since
    while True:
        cur = _step_forward(cur, step)
        if cur >= until:
            break
        points.append(cur)
    points.append(until)
    return points


async def _running_sum_series(
    s: AsyncSession, since: date, until: date, step: str, account_id: uuid.UUID | None,
) -> list[dict]:
    grid = _date_grid(since, until, step)

    q = select(Transaction.occurred_at, Transaction.amount_base_minor).order_by(
        Transaction.occurred_at)
    if account_id is not None:
        q = q.where(Transaction.account_id == account_id)
    rows = (await s.execute(q)).all()

    out: list[dict] = []
    idx = 0
    n = len(rows)
    running = 0
    for point in grid:
        boundary = _end_of_day(point)
        while idx < n and rows[idx][0] <= boundary:
            running += int(rows[idx][1])
            idx += 1
        out.append({"at": point, "value_base_minor": running})
    return out


async def account_series(
    s: AsyncSession, account_id: uuid.UUID, since: date, until: date, step: str,
) -> list[dict]:
    """Накопительный баланс счёта (или копилки — она тоже Account) по сетке дат."""
    return await _running_sum_series(s, since, until, step, account_id)


async def accounts_total_series(s: AsyncSession, since: date, until: date, step: str) -> list[dict]:
    """Накопительный баланс по ВСЕМ транзакциям (счётная часть капитала)."""
    return await _running_sum_series(s, since, until, step, None)
