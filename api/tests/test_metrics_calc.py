from datetime import date
from decimal import Decimal

import pytest

from app import metrics_calc as mc


def test_same_day_bounds_compares_like_for_like():
    """Главное свойство: неполный месяц сравнивается с таким же неполным."""
    cur_start, cur_end, prev_start, prev_end = mc.same_day_bounds(date(2026, 8, 16))
    assert (cur_start, cur_end) == (date(2026, 8, 1), date(2026, 8, 16))
    assert (prev_start, prev_end) == (date(2026, 7, 1), date(2026, 7, 16))


def test_same_day_bounds_clamps_to_short_month():
    """31 марта не с чем сравнивать в феврале — берём последний день февраля."""
    _, _, prev_start, prev_end = mc.same_day_bounds(date(2026, 3, 31))
    assert (prev_start, prev_end) == (date(2026, 2, 1), date(2026, 2, 28))


def test_same_day_bounds_january_looks_into_december():
    _, _, prev_start, prev_end = mc.same_day_bounds(date(2026, 1, 10))
    assert (prev_start, prev_end) == (date(2025, 12, 1), date(2025, 12, 10))


def test_savings_rate():
    assert mc.savings_rate(200000, 150000) == Decimal("25")


def test_savings_rate_without_income_is_none():
    """Месяц без доходов — «—» на экране, а не деление на ноль."""
    assert mc.savings_rate(0, 15000) is None


def test_savings_rate_can_go_negative():
    assert mc.savings_rate(100000, 150000) == Decimal("-50")


def test_portfolio_return():
    assert mc.portfolio_return_pct(100000, 112500) == Decimal("12.5")


def test_portfolio_return_without_cost_is_none():
    assert mc.portfolio_return_pct(0, 5000) is None


@pytest.mark.parametrize("my,rival,direction,expected", [
    (Decimal(22), Decimal(30), "higher_wins", False),
    (Decimal(30), Decimal(30), "higher_wins", True),     # равенство — не проигрыш
    (Decimal(31), Decimal(30), "higher_wins", True),
    (Decimal(900), Decimal(1000), "lower_wins", True),   # расходы: меньше = лучше
    (Decimal(1100), Decimal(1000), "lower_wins", False),
    (None, Decimal(30), "higher_wins", False),           # значения нет — не зелёная
    (Decimal(30), None, "higher_wins", False),
])
def test_is_green(my, rival, direction, expected):
    assert mc.is_green(my, rival, direction) is expected
