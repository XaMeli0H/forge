"""Стрик заходов: длина текущей серии и рекорд.

Серия не обнуляется, пока сегодня ещё не наступил разрыв: если последний
заход был вчера, серия жива — иначе стрик умирал бы каждое утро до открытия.
"""
from datetime import date, timedelta


def current(dates: list[date], today: date) -> int:
    known = set(dates)
    cursor = today if today in known else today - timedelta(days=1)
    if cursor not in known:
        return 0
    length = 0
    while cursor in known:
        length += 1
        cursor -= timedelta(days=1)
    return length


def record(dates: list[date]) -> int:
    known = sorted(set(dates))
    best = run = 0
    prev: date | None = None
    for d in known:
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best
