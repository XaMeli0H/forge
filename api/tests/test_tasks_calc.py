from datetime import date

from app.tasks_calc import is_overdue

TODAY = date(2026, 8, 15)


def test_open_task_past_due_is_overdue() -> None:
    assert is_overdue(date(2026, 8, 14), False, TODAY) is True


def test_due_today_is_not_overdue() -> None:
    assert is_overdue(TODAY, False, TODAY) is False


def test_future_due_is_not_overdue() -> None:
    assert is_overdue(date(2026, 8, 16), False, TODAY) is False


def test_done_task_is_never_overdue() -> None:
    assert is_overdue(date(2026, 8, 1), True, TODAY) is False


def test_task_without_due_date_is_never_overdue() -> None:
    assert is_overdue(None, False, TODAY) is False
