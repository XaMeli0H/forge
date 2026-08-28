"""Чистая арифметика финансовых целей — без БД, чтобы покрыть юнитами."""
from datetime import date


def progress(target_minor: int | None, saved_minor: int) -> int | None:
    """Прогресс в целых процентах, зажатый в 0..100.

    Без денежного таргета (цель вроде «полумарафон») процента не существует —
    это не 0%, а именно «не применимо», поэтому None.
    """
    if not target_minor:
        return None
    return max(0, min(100, round(saved_minor * 100 / target_minor)))


def reached(target_minor: int | None, saved_minor: int) -> bool:
    """Накоплено ли на цель. Без денежного таргета — нет: цель вроде
    «полумарафон» деньгами не закрывается, и ноль здесь означает «суммы нет»,
    а не «сумма уже собрана»."""
    return bool(target_minor) and saved_minor >= target_minor


def remaining(target_minor: int | None, saved_minor: int) -> int | None:
    """Сколько ещё копить. Перевыполненная цель даёт 0, а не минус."""
    if target_minor is None:
        return None
    return max(0, target_minor - saved_minor)


def days_left(due: date | None, today: date) -> int | None:
    """Дней до срока; отрицательное — просрочка, None — цель без срока."""
    return None if due is None else (due - today).days
