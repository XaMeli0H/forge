"""Серии накопительного баланса из транзакций (running-sum по датам) и
инвест-серии/капитал из лога стоимости позиций (forward-fill).

Баланс на дату D для счёта = сумма `amount_base_minor` всех его транзакций с
`occurred_at <= конец дня D (UTC)`. Общий по счетам = то же без фильтра по
account_id (сумма ВСЕХ транзакций). Копилка — это тоже `Account`, поэтому
для неё используется тот же `account_series` — отдельной функции не нужно.

У инвестиций истории в транзакциях нет — их стоимость во времени лежит в
`InvestmentValueLog.value_base_minor`. Между записями держим последнее
известное значение (forward-fill); до первой записи — 0. Капитал = счёта/
копилки + инвестиции, БЕЗ долгов.
"""
import calendar
import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Investment, InvestmentValueLog, Transaction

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
    *, active_accounts_only: bool = False,
) -> list[dict]:
    grid = _date_grid(since, until, step)

    q = select(Transaction.occurred_at, Transaction.amount_base_minor).order_by(
        Transaction.occurred_at)
    if account_id is not None:
        q = q.where(Transaction.account_id == account_id)
    if active_accounts_only:
        q = q.join(Account, Account.id == Transaction.account_id).where(Account.is_active)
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
    """Накопительный баланс по транзакциям АКТИВНЫХ счетов (счётная часть капитала).

    Архивные счета (Account.is_active=False) исключены — иначе «Капитал» из
    /series разошёлся бы с balance_base_minor из /summary, который уже
    фильтрует Account.is_active.
    """
    return await _running_sum_series(s, since, until, step, None, active_accounts_only=True)


async def investment_series(
    s: AsyncSession, investment_id: uuid.UUID, since: date, until: date, step: str,
) -> list[dict]:
    """Стоимость позиции по сетке дат — forward-fill из InvestmentValueLog.

    В каждой точке сетки — последнее известное `value_base_minor` с
    `at <= конец_дня(точка)`; до первой записи лога — 0.
    """
    grid = _date_grid(since, until, step)

    q = (
        select(InvestmentValueLog.at, InvestmentValueLog.value_base_minor)
        .where(InvestmentValueLog.investment_id == investment_id)
        .order_by(InvestmentValueLog.at)
    )
    rows = (await s.execute(q)).all()

    out: list[dict] = []
    idx = 0
    n = len(rows)
    current = 0
    for point in grid:
        boundary = _end_of_day(point)
        while idx < n and rows[idx][0] <= boundary:
            current = int(rows[idx][1])
            idx += 1
        out.append({"at": point, "value_base_minor": current})
    return out


async def investments_series(s: AsyncSession, since: date, until: date, step: str) -> list[dict]:
    """Сумма forward-fill по АКТИВНЫМ позициям (инвестиционная часть капитала).

    Для каждой точки сетки — сумма последних известных `value_base_minor`
    каждой активной позиции. Закрытые/проданные позиции (`is_active=False`) не
    учитываются (Global Constraints), даже если у них есть записи в логе.
    Позиция без записей лога даёт нулевую серию.
    """
    grid = _date_grid(since, until, step)
    ids = (await s.scalars(select(Investment.id).where(Investment.is_active))).all()

    totals = [0] * len(grid)
    for investment_id in ids:
        per_position = await investment_series(s, investment_id, since, until, step)
        for i, point in enumerate(per_position):
            totals[i] += point["value_base_minor"]

    return [{"at": grid[i], "value_base_minor": totals[i]} for i in range(len(grid))]


async def investment_cost_series(
    s: AsyncSession, investment_id: uuid.UUID, since: date, until: date, step: str,
) -> list[dict]:
    """Вложенная стоимость (cost) позиции по сетке дат — forward-fill из InvestmentValueLog.

    Зеркало `investment_series`, но по `cost_base_minor` вместо `value_base_minor`:
    в каждой точке сетки — последнее известное `cost_base_minor` с
    `at <= конец_дня(точка)`; до первой записи лога — 0.
    """
    grid = _date_grid(since, until, step)

    q = (
        select(InvestmentValueLog.at, InvestmentValueLog.cost_base_minor)
        .where(InvestmentValueLog.investment_id == investment_id)
        .order_by(InvestmentValueLog.at)
    )
    rows = (await s.execute(q)).all()

    out: list[dict] = []
    idx = 0
    n = len(rows)
    current = 0
    for point in grid:
        boundary = _end_of_day(point)
        while idx < n and rows[idx][0] <= boundary:
            current = int(rows[idx][1])
            idx += 1
        out.append({"at": point, "cost_base_minor": current})
    return out


async def investments_cost_series(s: AsyncSession, since: date, until: date, step: str) -> list[dict]:
    """Сумма forward-fill `cost_base_minor` по АКТИВНЫМ позициям — зеркало `investments_series`.

    Закрытые/проданные позиции (`is_active=False`) не учитываются, как и в
    `investments_series` (Global Constraints).
    """
    grid = _date_grid(since, until, step)
    ids = (await s.scalars(select(Investment.id).where(Investment.is_active))).all()

    totals = [0] * len(grid)
    for investment_id in ids:
        per_position = await investment_cost_series(s, investment_id, since, until, step)
        for i, point in enumerate(per_position):
            totals[i] += point["cost_base_minor"]

    return [{"at": grid[i], "cost_base_minor": totals[i]} for i in range(len(grid))]


async def capital_series(s: AsyncSession, since: date, until: date, step: str) -> list[dict]:
    """Капитал = накопительный баланс счетов/копилок + инвестиции (БЕЗ долгов)."""
    accounts = await accounts_total_series(s, since, until, step)
    investments = await investments_series(s, since, until, step)
    return [
        {"at": a["at"], "value_base_minor": a["value_base_minor"] + i["value_base_minor"]}
        for a, i in zip(accounts, investments)
    ]
