"""Порядок карточек в колонке — чистая арифметика, чтобы покрыть юнитами.

Порядок хранится целым sort_order, а перемещение перенумеровывает затронутые
колонки целиком. Для личных досок на десятки карточек это проще и надёжнее
дробных позиций и LexoRank: нечему накапливать погрешность и незачем
периодически «схлопывать» ключи.

Индекс всюду зажимается в допустимый диапазон, а не приводит к ошибке:
интерфейс рисует перенос оптимистично и легко присылает индекс от состояния,
которое на полсекунды устарело.
"""
from typing import TypeVar

T = TypeVar("T")


def _clamp(index: int, high: int) -> int:
    return max(0, min(index, high))


def move_within(items: list[T], item: T, to_index: int) -> list[T]:
    """Переставить элемент внутри списка. to_index — позиция в итоговом списке."""
    if item not in items:
        return list(items)
    rest = [x for x in items if x != item]
    at = _clamp(to_index, len(rest))
    return rest[:at] + [item] + rest[at:]


def move_across(src: list[T], dst: list[T], item: T, to_index: int) -> tuple[list[T], list[T]]:
    """Перенести элемент из одного списка в другой. Исходные списки не меняются."""
    if item not in src:
        return list(src), list(dst)
    new_src = [x for x in src if x != item]
    new_dst = list(dst)
    at = _clamp(to_index, len(new_dst))
    new_dst.insert(at, item)
    return new_src, new_dst
