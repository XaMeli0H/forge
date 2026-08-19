from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import debts_service, fx, stats
from app import pockets as pockets_svc
from app.db import get_session
from app.models import Account, Debt, Investment, Transaction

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

    # «Потрачено» за календарный месяц. Определение живёт в app/stats.py —
    # им же считается разрез по категориям, иначе итог на Пульте разошёлся бы
    # с суммой категорий.
    neg = stats.spent_expr()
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

    pocket_items = await pockets_svc.with_balances(s)
    out["pockets"] = {
        "total_minor": sum(i["balance_minor"] for i in pocket_items),
        "items": pocket_items,
    }

    open_debts = list(await s.scalars(select(Debt).where(Debt.status == "open")))
    lent_open = borrowed_open = overdue_count = 0
    debts_fx_partial = False
    next_due: Debt | None = None
    for d in open_debts:
        # Гасим в валюте долга, конвертируем уже остаток: 4 500 ₴ — это не
        # 4 500 €, а без конвертации итог раздувался в десятки раз и расходился
        # с метрикой долгов на Пульте, которая курс учитывает.
        remaining = max(d.amount_minor - await debts_service.repaid(s, d), 0)
        try:
            remaining_eur, _ = await fx.to_eur_minor(remaining, d.currency, today)
        except fx.FxUnavailable:
            # НБУ лёг — исключаем валюту ТОЛЬКО из денежной суммы и сигналим
            # фронту, как уже сделано для инвестиций. Просрочка и ближайший
            # дедлайн от курса не зависят: пропустить долг целиком означало бы
            # сказать «просрочек нет», когда они есть.
            debts_fx_partial = True
            remaining_eur = 0
        if d.direction == "lent":
            lent_open += remaining_eur
        else:
            borrowed_open += remaining_eur
        if d.due_date is not None:
            if d.due_date < today:
                overdue_count += 1
            if next_due is None or d.due_date < next_due.due_date:
                next_due = d
    out["debts"] = {
        "lent_open_minor": int(lent_open),
        "borrowed_open_minor": int(borrowed_open),
        "overdue_count": overdue_count,
        "next_due": {
            "counterparty": next_due.counterparty,
            "due_date": next_due.due_date.isoformat(),
            "direction": next_due.direction,
        } if next_due else None,
    }
    if debts_fx_partial:
        out["debts"]["fx_partial"] = True

    # Инвестиции — сумма по активным позициям, сгруппированная по валюте (обычно
    # 1-2 валюты за запрос), каждая конвертируется в EUR через fx (кэш по
    # (currency, date) — повторный вызов той же валюты не бьёт по сети).
    inv_rows = (await s.execute(
        select(Investment.currency,
               func.coalesce(func.sum(Investment.cost_minor), 0),
               func.coalesce(func.sum(Investment.value_minor), 0),
               func.count())
        .where(Investment.is_active).group_by(Investment.currency)
    )).all()

    cost_base = value_base = count = 0
    fx_partial = False
    for currency, cost_sum, value_sum, cnt in inv_rows:
        count += cnt
        try:
            cost_eur, _ = await fx.to_eur_minor(int(cost_sum), currency, today)
            value_eur, _ = await fx.to_eur_minor(int(value_sum), currency, today)
        except fx.FxUnavailable:
            # НБУ лёг для этой валюты — не роняем весь /summary (грузится на
            # каждой странице), просто исключаем валюту из EUR-суммы и
            # сигналим фронту частичный результат. EUR-позиции сюда не
            # попадают: fx.to_eur_minor для EUR — чистый passthrough без сети.
            fx_partial = True
            continue
        cost_base += cost_eur
        value_base += value_eur

    out["investments"] = {
        "cost_base_minor": int(cost_base),
        "value_base_minor": int(value_base),
        "count": int(count),
    }
    if fx_partial:
        out["investments"]["fx_partial"] = True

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
