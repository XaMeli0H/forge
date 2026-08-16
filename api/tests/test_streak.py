from datetime import date

from app import streak

D = date


def test_streak_counts_back_from_today():
    dates = [D(2026, 8, 14), D(2026, 8, 15), D(2026, 8, 16)]
    assert streak.current(dates, D(2026, 8, 16)) == 3


def test_streak_survives_until_yesterday():
    """Сегодня ещё не заходил — вчерашняя серия жива, а не обнулена."""
    dates = [D(2026, 8, 14), D(2026, 8, 15)]
    assert streak.current(dates, D(2026, 8, 16)) == 2


def test_streak_breaks_after_skipped_day():
    dates = [D(2026, 8, 10), D(2026, 8, 11), D(2026, 8, 14)]
    assert streak.current(dates, D(2026, 8, 16)) == 0


def test_streak_ignores_gaps_before_the_tail():
    dates = [D(2026, 8, 1), D(2026, 8, 2), D(2026, 8, 15), D(2026, 8, 16)]
    assert streak.current(dates, D(2026, 8, 16)) == 2


def test_streak_empty():
    assert streak.current([], D(2026, 8, 16)) == 0


def test_record_is_longest_run_ever():
    dates = [D(2026, 8, 1), D(2026, 8, 2), D(2026, 8, 3),
             D(2026, 8, 10), D(2026, 8, 11)]
    assert streak.record(dates) == 3


def test_record_handles_month_boundary():
    dates = [D(2026, 7, 30), D(2026, 7, 31), D(2026, 8, 1)]
    assert streak.record(dates) == 3


def test_record_empty():
    assert streak.record([]) == 0
