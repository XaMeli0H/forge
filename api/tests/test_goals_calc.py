from datetime import date

from app.goals_calc import days_left, progress, remaining


def test_progress_basic() -> None:
    assert progress(0, 10000) == 0
    assert progress(2500, 10000) == 25
    assert progress(10000, 10000) == 100


def test_progress_clamped_and_rounded() -> None:
    assert progress(20000, 10000) == 100      # перебор не даёт >100
    assert progress(-500, 10000) == 0         # отрицательный остаток не даёт <0
    assert progress(3333, 10000) == 33        # округление до целых процентов


def test_progress_zero_or_negative_target() -> None:
    # цель без суммы — считать нечего, но и падать нельзя
    assert progress(500, 0) == 0
    assert progress(500, -100) == 0


def test_remaining() -> None:
    assert remaining(2500, 10000) == 7500
    assert remaining(10000, 10000) == 0
    assert remaining(12000, 10000) == 0       # накопил больше — «осталось 0», не минус


def test_days_left() -> None:
    today = date(2026, 8, 15)
    assert days_left(date(2026, 8, 20), today) == 5
    assert days_left(today, today) == 0
    assert days_left(date(2026, 8, 10), today) == -5   # просрочка — отрицательное
    assert days_left(None, today) is None
