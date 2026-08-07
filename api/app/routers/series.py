"""Обобщённый роутер `/series` — точки для графиков (Task 5.3).

Читает уже-EUR поля (`amount_base_minor`/`value_base_minor`) из `series_service`
и НЕ дёргает `fx` — здесь нет курса, который может быть недоступен, поэтому
503/FxUnavailable тут не нужен (в отличие от `/summary`).
"""
import calendar
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import series_service as svc
from app.db import get_session
from app.models import InvestmentValueLog, Transaction

router = APIRouter(tags=["series"])

_MONTH_PERIOD_RE = re.compile(r"^month:(\d{4})-(\d{2})$")


def _now() -> datetime:  # вынесено для подмены в тестах
    return datetime.now(timezone.utc)


async def _earliest_data_date(s: AsyncSession) -> date | None:
    """Самая ранняя дата среди транзакций и записей лога стоимости инвестиций.

    Два отдельных запроса, а не один select с двумя агрегатами по разным
    таблицам: без join это декартово произведение, и если одна из таблиц
    пуста — весь результат пуст, и оба min() ошибочно возвращают NULL.
    """
    tx_min = await s.scalar(select(func.min(Transaction.occurred_at)))
    log_min = await s.scalar(select(func.min(InvestmentValueLog.at)))
    candidates = [d.date() for d in (tx_min, log_min) if d is not None]
    return min(candidates) if candidates else None


async def _bounds(s: AsyncSession, period: str) -> tuple[date, date, str]:
    """`period` → `(since, until, step)`; `until` всегда сегодня."""
    today = _now().date()
    if period == "1m":
        return today - timedelta(days=30), today, "day"
    if period == "3m":
        return today - timedelta(days=90), today, "week"
    if period == "6m":
        return today - timedelta(days=180), today, "week"
    if period == "1y":
        return today - timedelta(days=365), today, "month"
    if period == "all":
        since = await _earliest_data_date(s) or today
        return since, today, "month"
    m = _MONTH_PERIOD_RE.match(period)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        try:
            since = date(year, month, 1)
        except ValueError as e:
            raise HTTPException(422, f"некорректный period: {period!r}") from e
        until = date(year, month, calendar.monthrange(year, month)[1])
        return since, until, "day"
    raise HTTPException(422, f"неизвестный period: {period!r}")


def _parse_uuid(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError as e:
        raise HTTPException(422, f"некорректный uuid: {raw!r}") from e


@router.get("/series")
async def series(entity: str, period: str, s: AsyncSession = Depends(get_session)) -> list[dict]:
    since, until, step = await _bounds(s, period)

    # cost_points остаётся None для entity без осмысленного "вложено" (capital/account/pocket) —
    # там поле cost_base_minor в ответе отсутствует.
    cost_points: list[dict] | None = None
    if entity == "capital":
        points = await svc.capital_series(s, since, until, step)
    elif entity == "investments":
        points = await svc.investments_series(s, since, until, step)
        cost_points = await svc.investments_cost_series(s, since, until, step)
    elif entity.startswith("investment:"):
        inv_id = _parse_uuid(entity.removeprefix("investment:"))
        points = await svc.investment_series(s, inv_id, since, until, step)
        cost_points = await svc.investment_cost_series(s, inv_id, since, until, step)
    elif entity.startswith("account:"):
        acc_id = _parse_uuid(entity.removeprefix("account:"))
        points = await svc.account_series(s, acc_id, since, until, step)
    elif entity.startswith("pocket:"):
        # Копилка — тоже Account, отдельной серии для неё в service нет.
        pocket_id = _parse_uuid(entity.removeprefix("pocket:"))
        points = await svc.account_series(s, pocket_id, since, until, step)
    else:
        raise HTTPException(422, f"неизвестный entity: {entity!r}")

    if cost_points is None:
        return [{"at": p["at"].isoformat(), "value_base_minor": p["value_base_minor"]} for p in points]

    # points и cost_points посчитаны на одной сетке (те же since/until/step) — склейка по индексу.
    return [
        {
            "at": p["at"].isoformat(),
            "value_base_minor": p["value_base_minor"],
            "cost_base_minor": c["cost_base_minor"],
        }
        for p, c in zip(points, cost_points)
    ]
