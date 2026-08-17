from datetime import date

from app.goals_calc import days_left, progress, remaining


def test_progress_basic() -> None:
    assert progress(10000, 0) == 0
    assert progress(10000, 2500) == 25
    assert progress(10000, 10000) == 100


def test_progress_clamped_and_rounded() -> None:
    assert progress(10000, 20000) == 100      # перебор не даёт >100
    assert progress(10000, -500) == 0         # отрицательный остаток не даёт <0
    assert progress(10000, 3333) == 33        # округление до целых процентов


def test_progress_without_target() -> None:
    # без денежной цели (в т.ч. явного нуля) процента не существует — не 0%, а None
    assert progress(None, 500) is None
    assert progress(0, 500) is None
    assert progress(-100, 500) == 0           # отрицательная цель — не «нет цели», просто клампится в 0


def test_remaining() -> None:
    assert remaining(10000, 2500) == 7500
    assert remaining(10000, 10000) == 0
    assert remaining(10000, 12000) == 0       # накопил больше — «осталось 0», не минус
    assert remaining(None, 500) is None       # без цели «осталось» тоже не определено


def test_days_left() -> None:
    today = date(2026, 8, 15)
    assert days_left(date(2026, 8, 20), today) == 5
    assert days_left(today, today) == 0
    assert days_left(date(2026, 8, 10), today) == -5   # просрочка — отрицательное
    assert days_left(None, today) is None
