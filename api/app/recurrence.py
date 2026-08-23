"""Повторяющиеся задачи: разбор правила и расчёт следующей даты.

Правило — короткая строка, а не RRULE: полноценный RRULE тянет зависимость
ради случаев, которых в личном планировщике не бывает.

    daily              каждый день
    every:3d           раз в N дней
    weekly:mo,we,fr    по дням недели
    monthly:15         числом месяца
    yearly:03-08       датой в году

Чистый модуль без БД — вся арифметика дат покрыта юнитами: это место, где
ошибки не видны глазом (31-е в феврале, 29 февраля в невисокосный год,
задача, закрытая через месяц после срока).
"""
import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

WEEKDAYS = ("mo", "tu", "we", "th", "fr", "sa", "su")
WEEKDAY_RU = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")
MONTHS_RU_GENITIVE = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)


@dataclass(frozen=True)
class Rule:
    kind: str                 # daily | every | weekly | monthly | yearly
    days: int = 0             # every
    weekdays: tuple[int, ...] = ()   # weekly, 0 = понедельник
    day: int = 0              # monthly
    month: int = 0            # yearly


def parse_rule(rule: str | None) -> Rule | None:
    """Разобрать правило. Мусор даёт None, а не исключение: правило приходит
    из формы, и опечатка не должна ломать закрытие карточки."""
    if not rule:
        return None
    rule = rule.strip().lower()
    if rule == "daily":
        return Rule("daily")

    if m := re.fullmatch(r"every:(\d+)d", rule):
        days = int(m.group(1))
        return Rule("every", days=days) if days >= 1 else None

    if m := re.fullmatch(r"weekly:([a-z,]+)", rule):
        names = [x for x in m.group(1).split(",") if x]
        if not names or any(n not in WEEKDAYS for n in names):
            return None
        return Rule("weekly", weekdays=tuple(sorted(WEEKDAYS.index(n) for n in names)))

    if m := re.fullmatch(r"monthly:(\d+)", rule):
        day = int(m.group(1))
        return Rule("monthly", day=day) if 1 <= day <= 31 else None

    if m := re.fullmatch(r"yearly:(\d{2})-(\d{2})", rule):
        month, day = int(m.group(1)), int(m.group(2))
        if not 1 <= month <= 12:
            return None
        # 29 февраля — законная дата правила: в невисокосный год она зажмётся
        # к 28-му (см. _clamp), поэтому проверяем по високосному 2024-му.
        if not 1 <= day <= calendar.monthrange(2024, month)[1]:
            return None
        return Rule("yearly", day=day, month=month)

    return None


def _clamp(year: int, month: int, day: int) -> date:
    """Дата с зажатым днём: 31-е в феврале становится последним днём месяца,
    а не пропускает месяц целиком."""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _add_months(year: int, month: int, by: int) -> tuple[int, int]:
    index = (year * 12 + month - 1) + by
    return index // 12, index % 12 + 1


def next_due(rule: str | None, after: date | None, today: date) -> date | None:
    """Первая дата по правилу строго позже базы.

    База — максимум из срока закрытой задачи и сегодня. Без «сегодня» задача,
    закрытая через месяц после срока, породила бы копию, уже просроченную в
    момент создания; без «срока» повтор задачи с будущим сроком сбился бы на
    сегодняшний день.
    """
    parsed = parse_rule(rule)
    if parsed is None:
        return None
    base = max(after, today) if after is not None else today

    if parsed.kind == "daily":
        return base + timedelta(days=1)

    if parsed.kind == "every":
        return base + timedelta(days=parsed.days)

    if parsed.kind == "weekly":
        for step in range(1, 8):
            candidate = base + timedelta(days=step)
            if candidate.weekday() in parsed.weekdays:
                return candidate
        return None   # недостижимо: за 7 дней встречается любой день недели

    if parsed.kind == "monthly":
        candidate = _clamp(base.year, base.month, parsed.day)
        if candidate > base:
            return candidate
        return _clamp(*_add_months(base.year, base.month, 1), parsed.day)

    candidate = _clamp(base.year, parsed.month, parsed.day)
    return candidate if candidate > base else _clamp(base.year + 1, parsed.month, parsed.day)


def describe_rule(rule: str | None) -> str:
    """Человеческая подпись правила. Пустая строка, если правила нет."""
    parsed = parse_rule(rule)
    if parsed is None:
        return ""
    if parsed.kind == "daily":
        return "каждый день"
    if parsed.kind == "every":
        return f"каждые {parsed.days} дня" if parsed.days < 5 else f"каждые {parsed.days} дней"
    if parsed.kind == "weekly":
        return "каждые " + ", ".join(WEEKDAY_RU[i] for i in parsed.weekdays)
    if parsed.kind == "monthly":
        return f"{parsed.day}-го числа"
    return f"каждое {parsed.day} {MONTHS_RU_GENITIVE[parsed.month - 1]}"
