"""Значения авто-метрик из существующих финансовых данных."""
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import debts_service, metrics_calc, stats
from app.models import Debt, Investment, Metric, Transaction


def _today() -> date:      # вынесено для подмены в тестах
    return datetime.now(timezone.utc).date()


def _utc(d: date, end: bool = False) -> datetime:
    return datetime.combine(d, time.max if end else time.min, timezone.utc)


async def _spend_minor(s: AsyncSession, since: date, until: date) -> int:
    """Положительная сумма трат за период (в БД траты отрицательные)."""
    total = await s.scalar(select(func.coalesce(func.sum(stats.spent_expr()), 0)).where(
        Transaction.occurred_at >= _utc(since), Transaction.occurred_at <= _utc(until, end=True)))
    return -int(total or 0)


async def _income_minor(s: AsyncSession, since: date, until: date) -> int:
    total = await s.scalar(select(func.coalesce(func.sum(Transaction.amount_base_minor), 0)).where(
        Transaction.amount_base_minor > 0, Transaction.kind == "regular",
        Transaction.occurred_at >= _utc(since), Transaction.occurred_at <= _utc(until, end=True)))
    return int(total or 0)


async def _debt_state(s: AsyncSession) -> tuple[int, str]:
    """Остаток по открытым долгам и подпись с ближайшим дедлайном."""
    debts = list(await s.scalars(select(Debt).where(Debt.status == "open")))
    remaining = 0
    nearest: Debt | None = None
    for d in debts:
        remaining += max(d.amount_minor - await debts_service.repaid(s, d), 0)
        if d.due_date and (nearest is None or d.due_date < nearest.due_date):
            nearest = d
    if nearest is None:
        return remaining, ""
    overdue = nearest.due_date < _today()
    prefix = "просрочен" if overdue else "ближайший"
    return remaining, f"{prefix}: {nearest.counterparty} · {nearest.due_date.isoformat()}"


async def _auto_value(s: AsyncSession, kind: str) -> tuple[Decimal | None, Decimal | None, str]:
    """(моё значение, значение соперника или None если из настройки, подсказка)."""
    today = _today()
    cur_start, cur_end, prev_start, prev_end = metrics_calc.same_day_bounds(today)

    if kind == "expenses_vs_prev_month":
        my = Decimal(await _spend_minor(s, cur_start, cur_end)) / 100
        rival = Decimal(await _spend_minor(s, prev_start, prev_end)) / 100
        return my.quantize(Decimal("0.01")), rival.quantize(Decimal("0.01")), ""

    if kind == "savings_rate":
        income = await _income_minor(s, cur_start, cur_end)
        expense = await _spend_minor(s, cur_start, cur_end)
        return metrics_calc.savings_rate(income, expense), None, ""

    if kind == "debt_burndown":
        remaining, hint = await _debt_state(s)
        return (Decimal(remaining) / 100).quantize(Decimal("0.01")), None, hint

    if kind == "invest_vs_benchmark":
        cost, value = (await s.execute(select(
            func.coalesce(func.sum(Investment.cost_minor), 0),
            func.coalesce(func.sum(Investment.value_minor), 0),
        ).where(Investment.is_active))).one()
        return metrics_calc.portfolio_return_pct(int(cost), int(value)), None, ""

    return None, None, ""


async def board(s: AsyncSession) -> list[dict]:
    metrics = list(await s.scalars(
        select(Metric).where(Metric.is_active).order_by(Metric.sort_order, Metric.title)))
    out = []
    for m in metrics:
        my, rival, hint = (await _auto_value(s, m.auto_kind or "")
                           if m.source == "finance_auto" else (m.my_value, None, ""))
        # Соперник из настройки метрики важнее вычисленного: таргет задаёт
        # пользователь, а prev_period взять неоткуда, кроме расчёта.
        rival_value = rival if m.rival_kind == "prev_period" else m.rival_value
        out.append({
            "id": str(m.id), "title": m.title, "unit": m.unit, "source": m.source,
            "auto_kind": m.auto_kind,
            "my_value": str(my) if my is not None else None,
            "rival_kind": m.rival_kind, "rival_label": m.rival_label,
            "rival_value": str(rival_value) if rival_value is not None else None,
            "direction": m.direction,
            "is_green": metrics_calc.is_green(my, rival_value, m.direction),
            "hint": hint,
        })
    return out
