"""Значения авто-метрик из существующих финансовых данных."""
from datetime import date, datetime, time, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import debts_service, fx, metrics_calc, stats
from app.models import Debt, Investment, Metric, Transaction

_DISPLAY_QUANT = Decimal("0.01")


def _today() -> date:      # вынесено для подмены в тестах
    return datetime.now(timezone.utc).date()


def _utc(d: date, end: bool = False) -> datetime:
    return datetime.combine(d, time.max if end else time.min, timezone.utc)


def _fmt(value: Decimal | int | None) -> str | None:
    """Единый формат вывода — 2 знака после запятой (§9 ревью): иначе
    auto-значение ("0.00") и rival_value из Numeric(18,4) ("8.0000") на
    одной карточке выглядят как два разных формата. Значение может прийти
    как int — до `session.commit()` атрибут модели ещё не прошёл через
    приведение типов SQLAlchemy/Numeric, поэтому не полагаемся на Decimal."""
    if value is None:
        return None
    return str(Decimal(value).quantize(_DISPLAY_QUANT, rounding=ROUND_HALF_UP))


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


async def _debt_state(s: AsyncSession, today: date) -> tuple[Decimal | None, str]:
    """Остаток по своим долгам (то, что должен я — актив на балансе не
    трогаем, это забота /summary) в EUR и подпись с ближайшим дедлайном.

    Только `direction == "borrowed"`: деньги, которые должны мне, — не
    долговая нагрузка, а нехватка выжигать нечего (это дефект брифа задачи —
    изначально суммировались оба направления).
    """
    debts = list(await s.scalars(
        select(Debt).where(Debt.status == "open", Debt.direction == "borrowed")))
    by_currency: dict[str, int] = {}
    nearest: Debt | None = None
    for d in debts:
        remaining = max(d.amount_minor - await debts_service.repaid(s, d), 0)
        by_currency[d.currency] = by_currency.get(d.currency, 0) + remaining
        if d.due_date and (nearest is None or d.due_date < nearest.due_date):
            nearest = d

    hint = ""
    if nearest is not None:
        overdue = nearest.due_date < today
        prefix = "просрочен" if overdue else "ближайший"
        hint = f"{prefix}: {nearest.counterparty} · {nearest.due_date.isoformat()}"

    # Разные валюты долга нельзя складывать миноры напрямую (как и в
    # /summary) — переводим каждую валюту в EUR отдельно.
    total_minor = 0
    for currency, minor in by_currency.items():
        try:
            eur, _rate = await fx.to_eur_minor(minor, currency, today)
        except fx.FxUnavailable:
            # /metrics — главный ежедневный экран, он не имеет права падать
            # оттого, что лёг НБУ. В отличие от /summary (503 у него
            # допустим — это разовый виджет) здесь просто прочерк.
            return None, hint
        total_minor += eur
    return (Decimal(total_minor) / 100).quantize(_DISPLAY_QUANT), hint


async def _invest_totals(s: AsyncSession, today: date) -> tuple[int, int] | None:
    """(вложено, стоит сейчас) в EUR по всем активным позициям, как в
    /summary. None — если курс недоступен: карточка должна показать
    прочерк, а не завышенную/заниженную сумму от сложения валют напрямую."""
    rows = (await s.execute(select(
        Investment.currency,
        func.coalesce(func.sum(Investment.cost_minor), 0),
        func.coalesce(func.sum(Investment.value_minor), 0),
    ).where(Investment.is_active).group_by(Investment.currency))).all()

    cost_base = value_base = 0
    for currency, cost_sum, value_sum in rows:
        try:
            cost_eur, _rate = await fx.to_eur_minor(int(cost_sum), currency, today)
            value_eur, _rate = await fx.to_eur_minor(int(value_sum), currency, today)
        except fx.FxUnavailable:
            return None
        cost_base += cost_eur
        value_base += value_eur
    return cost_base, value_base


async def _auto_value(s: AsyncSession, kind: str) -> tuple[Decimal | None, Decimal | None, str]:
    """(моё значение, вычисленный соперник или None, подсказка)."""
    today = _today()
    cur_start, cur_end, prev_start, prev_end = metrics_calc.same_day_bounds(today)

    if kind == "expenses_vs_prev_month":
        my = Decimal(await _spend_minor(s, cur_start, cur_end)) / 100
        rival = Decimal(await _spend_minor(s, prev_start, prev_end)) / 100
        return my.quantize(_DISPLAY_QUANT), rival.quantize(_DISPLAY_QUANT), ""

    if kind == "savings_rate":
        income = await _income_minor(s, cur_start, cur_end)
        expense = await _spend_minor(s, cur_start, cur_end)
        return metrics_calc.savings_rate(income, expense), None, ""

    if kind == "debt_burndown":
        remaining, hint = await _debt_state(s, today)
        return remaining, None, hint

    if kind == "invest_vs_benchmark":
        totals = await _invest_totals(s, today)
        if totals is None:
            return None, None, ""
        cost, value = totals
        return metrics_calc.portfolio_return_pct(cost, value), None, ""

    return None, None, ""


async def board(s: AsyncSession) -> list[dict]:
    metrics = list(await s.scalars(
        select(Metric).where(Metric.is_active).order_by(Metric.sort_order, Metric.title)))
    out = []
    for m in metrics:
        my, rival, hint = (await _auto_value(s, m.auto_kind or "")
                           if m.source == "finance_auto" else (m.my_value, None, ""))
        # Соперник из настройки метрики важнее вычисленного — но вычисленный
        # соперник вообще существует только у авто-метрик с prev_period;
        # у ручной метрики `rival` всегда None, и его нельзя предпочитать
        # настроенному rival_value, иначе соперник молча пропадает.
        rival_value = (rival if m.source == "finance_auto" and m.rival_kind == "prev_period"
                       else m.rival_value)
        out.append({
            "id": str(m.id), "title": m.title, "unit": m.unit, "source": m.source,
            "auto_kind": m.auto_kind,
            "my_value": _fmt(my),
            "rival_kind": m.rival_kind, "rival_label": m.rival_label,
            "rival_value": _fmt(rival_value),
            "direction": m.direction,
            "is_green": metrics_calc.is_green(my, rival_value, m.direction),
            "hint": hint,
        })
    return out
