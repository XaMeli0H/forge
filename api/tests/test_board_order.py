"""Перенумерация порядка карточек — чистая логика, без БД.

Те же случаи продублированы в web/src/lib/boardOrder.test.ts: клиент рисует
перенос оптимистично, до ответа сервера, и если две реализации считают порядок
по-разному, интерфейс будет тихо врать до следующей перезагрузки.
"""
from app.board_order import move_across, move_within


def test_move_down_within_column():
    assert move_within(["a", "b", "c", "d"], "a", 2) == ["b", "c", "a", "d"]


def test_move_up_within_column():
    assert move_within(["a", "b", "c", "d"], "d", 1) == ["a", "d", "b", "c"]


def test_move_to_same_place_is_noop():
    assert move_within(["a", "b", "c"], "b", 1) == ["a", "b", "c"]


def test_index_past_end_clamps_to_end():
    """Оптимистичный UI шлёт индекс от чуть устаревшего состояния — это не
    повод для ошибки, зажимаем в допустимый диапазон."""
    assert move_within(["a", "b", "c"], "a", 99) == ["b", "c", "a"]


def test_negative_index_clamps_to_start():
    assert move_within(["a", "b", "c"], "c", -5) == ["c", "a", "b"]


def test_unknown_item_leaves_list_alone():
    assert move_within(["a", "b"], "z", 0) == ["a", "b"]


def test_move_across_into_empty_column():
    src, dst = move_across(["a", "b"], [], "a", 0)
    assert src == ["b"] and dst == ["a"]


def test_move_across_into_middle():
    src, dst = move_across(["a"], ["x", "y", "z"], "a", 2)
    assert src == [] and dst == ["x", "y", "a", "z"]


def test_move_across_clamps_index():
    src, dst = move_across(["a"], ["x"], "a", 99)
    assert src == [] and dst == ["x", "a"]


def test_move_across_unknown_item_leaves_both_alone():
    src, dst = move_across(["a"], ["x"], "z", 0)
    assert src == ["a"] and dst == ["x"]


def test_move_across_does_not_mutate_inputs():
    original_src, original_dst = ["a", "b"], ["x"]
    move_across(original_src, original_dst, "a", 0)
    assert original_src == ["a", "b"] and original_dst == ["x"]
