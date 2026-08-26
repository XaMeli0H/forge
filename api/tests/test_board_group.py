"""Группировка задач под целью — чистая логика, без БД."""
from app.board_group import group_under_goals


def test_tasks_move_under_their_goal():
    order = ["goal", "x", "task1", "y", "task2"]
    out = group_under_goals(order, {"task1": "g", "task2": "g"}, {"g": "goal"})
    assert out == ["goal", "task1", "task2", "x", "y"]


def test_manual_order_of_unrelated_cards_survives():
    order = ["x", "goal", "y", "task"]
    out = group_under_goals(order, {"task": "g"}, {"g": "goal"})
    assert out == ["x", "goal", "task", "y"]


def test_task_keeps_place_when_its_goal_is_in_another_column():
    """Цель лежит в соседней колонке — подставлять задачу некуда."""
    order = ["x", "task", "y"]
    assert group_under_goals(order, {"task": "g"}, {}) == ["x", "task", "y"]


def test_two_goals_keep_their_own_tasks():
    order = ["g1card", "g2card", "t2", "t1"]
    out = group_under_goals(
        order, {"t1": "g1", "t2": "g2"}, {"g1": "g1card", "g2": "g2card"})
    assert out == ["g1card", "t1", "g2card", "t2"]


def test_goal_card_is_never_hidden_under_another_goal():
    """Цель, зачем-то привязанная к другой цели, остаётся самостоятельной —
    иначе её собственные задачи выпали бы из выдачи."""
    order = ["g1card", "g2card", "t2"]
    out = group_under_goals(
        order, {"g2card": "g1", "t2": "g2"}, {"g1": "g1card", "g2": "g2card"})
    assert out == ["g1card", "g2card", "t2"]
    assert sorted(out) == sorted(order)


def test_order_is_a_permutation():
    order = ["a", "goal", "b", "t1", "c", "t2"]
    out = group_under_goals(order, {"t1": "g", "t2": "g"}, {"g": "goal"})
    assert sorted(out) == sorted(order)
    assert len(out) == len(order)


def test_empty_column():
    assert group_under_goals([], {}, {}) == []
