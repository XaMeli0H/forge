from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import fx
from app.db import get_session
from app.models import Account, Transaction

router = APIRouter(tags=["summary"])


def _now() -> datetime:  # вынесено для подмены в тестах
    return datetime.now(timezone.utc)


def _month_bounds(d: date) -> tuple[date, date]:
    """Начало текущего и прошлого календарного месяца (границы в UTC)."""
    start = d.replace(day=1)
    prev_start = (start - timedelta(days=1)).replace(day=1)
    return start, prev_start


def _utc(d: date) -> datetime:
    return datetime.combine(d, time.min, timezone.utc)


@router.get("/summary")
async def summary(display: str | None = None, s: AsyncSession = Depends(get_session)) -> dict:
    today = _now().date()
    m_start, prev_start = _month_bounds(today)

    # Балансы — производные от транзакций: одна агрегация по всем счетам, без N+1.
    acc_rows = (await s.execute(
        select(Account, func.coalesce(func.sum(Transaction.amount_minor), 0),
               func.coalesce(func.sum(Transaction.amount_base_minor), 0))
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.is_active).group_by(Account.id).order_by(Account.name)
    )).all()

    # «Потрачено» = сумма отрицательных amount_base_minor за календарный месяц.
    neg = case((Transaction.amount_base_minor < 0, Transaction.amount_base_minor), else_=0)
    spent, prev_spent = (await s.execute(select(
        func.coalesce(func.sum(neg).filter(Transaction.occurred_at >= _utc(m_start)), 0),
        func.coalesce(func.sum(neg).filter(
            Transaction.occurred_at >= _utc(prev_start),
            Transaction.occurred_at < _utc(m_start)), 0),
    ))).one()

    total = sum(base for _, _, base in acc_rows)
    out = {
        "balance_base_minor": int(total),
        "accounts": [{
            "id": str(a.id), "name": a.name, "currency": a.currency,
            "balance_minor": int(bal), "balance_base_minor": int(base),
        } for a, bal, base in acc_rows],
        "month": {"spent_base_minor": int(spent), "prev_spent_base_minor": int(prev_spent)},
    }
    if display and display != "EUR":
        # Смена отображаемой валюты — по сегодняшнему курсу поверх EUR-агрегатов,
        # сами транзакции не пересчитываются (спека §4).
        try:
            _, rate = await fx.to_eur_minor(100, display, today)
        except fx.FxUnavailable as e:
            raise HTTPException(503, f"курс недоступен: {e}") from e
        out["display"] = {
            "currency": display, "rate": str(rate),
            "balance_minor": int((Decimal(total) * rate).quantize(Decimal(1), ROUND_HALF_UP)),
        }
    return out
