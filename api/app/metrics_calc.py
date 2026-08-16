"""Чистые вычисления авто-метрик — без БД, чтобы их можно было проверять
таблично. Значения метрик — Decimal в единицах метрики (%, €), не минорные:
процент деньгами не является.
"""
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def same_day_bounds(today: date) -> tuple[date, date, date, date]:
    """Границы «этот месяц по сегодня» и «прошлый месяц по тот же день».

    День-к-дню, а не полный месяц против неполного (§4.3): 16 августа
    сравнивается с 1–16 июля, иначе счёт всегда в пользу прошлого месяца.
    """
    cur_start = today.replace(day=1)
    prev_year, prev_month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    prev_last = calendar.monthrange(prev_year, prev_month)[1]
    prev_start = date(prev_year, prev_month, 1)
    prev_end = date(prev_year, prev_month, min(today.day, prev_last))
    return cur_start, today, prev_start, prev_end


def _pct(part: int, whole: int) -> Decimal:
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def savings_rate(income_minor: int, expense_minor: int) -> Decimal | None:
    """(доходы − расходы) / доходы, %. Без доходов метрики нет — None."""
    if income_minor <= 0:
        return None
    return _pct(income_minor - expense_minor, income_minor)


def portfolio_return_pct(cost_minor: int, value_minor: int) -> Decimal | None:
    if cost_minor <= 0:
        return None
    return _pct(value_minor - cost_minor, cost_minor)


def is_green(my: Decimal | None, rival: Decimal | None, direction: str) -> bool:
    """Равенство считается выигрышем: догнал соперника — уже не отстаёшь."""
    if my is None or rival is None:
        return False
    return my >= rival if direction == "higher_wins" else my <= rival
