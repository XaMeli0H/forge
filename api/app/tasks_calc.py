"""Чистая логика задач — без БД, чтобы покрыть юнитами."""
from datetime import date


def is_overdue(due: date | None, done: bool, today: date) -> bool:
    """Просрочена ли задача. Срок «сегодня» ещё не просрочен; выполненная и
    бессрочная — никогда."""
    return not done and due is not None and due < today
