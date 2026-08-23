"""Расчёт следующей даты повторяющейся задачи.

Формат правила — короткая строка, а не RRULE: полноценный RRULE тянет
зависимость ради случаев, которых в личном планировщике не бывает.
"""
from datetime import date

import pytest

from app.recurrence import describe_rule, next_due, parse_rule


def d(s: str) -> date:
    return date.fromisoformat(s)


# --- ежедневно и через N дней ---

def test_daily_gives_next_day():
    assert next_due("daily", d("2026-08-23"), d("2026-08-23")) == d("2026-08-24")


def test_every_n_days():
    assert next_due("every:3d", d("2026-08-23"), d("2026-08-23")) == d("2026-08-26")


def test_missed_dates_do_not_pile_up():
    """Задачу закрыли через месяц после срока: следующая должна встать в
    будущее, а не наплодить десяток просроченных копий."""
    assert next_due("daily", d("2026-07-01"), d("2026-08-23")) == d("2026-08-24")


def test_future_due_date_is_respected():
    """Срок ещё не наступил, а задачу уже закрыли — следующий повтор
    отсчитывается от срока, а не от сегодня."""
    assert next_due("daily", d("2026-09-10"), d("2026-08-23")) == d("2026-09-11")


def test_card_without_due_date_counts_from_today():
    assert next_due("daily", None, d("2026-08-23")) == d("2026-08-24")


# --- по дням недели ---

def test_weekly_single_day_jumps_a_week():
    # 2026-08-24 — понедельник.
    assert next_due("weekly:mo", d("2026-08-24"), d("2026-08-24")) == d("2026-08-31")


def test_weekly_several_days_takes_the_nearest():
    # 2026-08-24 понедельник → ближайшая среда 26-го.
    assert next_due("weekly:mo,we,fr", d("2026-08-24"), d("2026-08-24")) == d("2026-08-26")


def test_weekly_wraps_over_the_weekend():
    # 2026-08-28 пятница → следующий понедельник 31-го.
    assert next_due("weekly:mo,we,fr", d("2026-08-28"), d("2026-08-28")) == d("2026-08-31")


# --- по числу месяца ---

def test_monthly_takes_next_month():
    assert next_due("monthly:15", d("2026-08-15"), d("2026-08-15")) == d("2026-09-15")


def test_monthly_31_lands_on_the_last_day_of_february():
    """31-е числа в феврале не существует — зажимаем к последнему дню месяца,
    а не пропускаем месяц целиком."""
    assert next_due("monthly:31", d("2026-01-31"), d("2026-01-31")) == d("2026-02-28")


def test_monthly_31_in_leap_february():
    assert next_due("monthly:31", d("2028-01-31"), d("2028-01-31")) == d("2028-02-29")


def test_monthly_within_the_same_month():
    assert next_due("monthly:25", d("2026-08-01"), d("2026-08-01")) == d("2026-08-25")


# --- ежегодно ---

def test_yearly_takes_next_year():
    assert next_due("yearly:03-08", d("2026-05-01"), d("2026-05-01")) == d("2027-03-08")


def test_yearly_within_the_same_year():
    assert next_due("yearly:12-31", d("2026-05-01"), d("2026-05-01")) == d("2026-12-31")


def test_yearly_29_february_clamps_in_common_year():
    assert next_due("yearly:02-29", d("2026-01-01"), d("2026-01-01")) == d("2026-02-28")


# --- мусор ---

@pytest.mark.parametrize("rule", [
    "", "   ", "нечто", "weekly:", "weekly:xx", "every:0d", "every:-3d", "every:d",
    "monthly:0", "monthly:32", "monthly:", "yearly:13-01", "yearly:02-30", "yearly:xx",
])
def test_garbage_rules_are_rejected_quietly(rule):
    """Мусорное правило возвращает None, а не роняет запрос: правило приходит
    из формы, и опечатка не должна ломать закрытие карточки."""
    assert parse_rule(rule) is None
    assert next_due(rule, d("2026-08-23"), d("2026-08-23")) is None


def test_none_rule_is_not_a_repeat():
    assert next_due(None, d("2026-08-23"), d("2026-08-23")) is None


# --- описание ---

def test_describe_rule_is_human_readable():
    assert describe_rule("daily") == "каждый день"
    assert describe_rule("every:3d") == "каждые 3 дня"
    assert describe_rule("weekly:mo,we,fr") == "каждые пн, ср, пт"
    assert describe_rule("monthly:15") == "15-го числа"
    assert describe_rule("yearly:03-08") == "каждое 8 марта"
    assert describe_rule("мусор") == ""
