"""Чистая арифметика финансовых целей — без БД, чтобы покрыть юнитами."""
from datetime import date


def progress(saved_minor: int, target_minor: int) -> int:
    """Прогресс в целых процентах, зажатый в 0..100."""
    if target_minor <= 0:
        return 0
    return max(0, min(100, round(saved_minor / target_minor * 100)))


def remaining(saved_minor: int, target_minor: int) -> int:
    """Сколько ещё копить. Перевыполненная цель даёт 0, а не минус."""
    return max(0, target_minor - saved_minor)


def days_left(due: date | None, today: date) -> int | None:
    """Дней до срока; отрицательное — просрочка, None — цель без срока."""
    return None if due is None else (due - today).days
