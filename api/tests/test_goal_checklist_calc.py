"""Чек-лист проработки цели — чистая логика, без БД.

Ключи продублированы литералом здесь и в web/src/lib/goalChecklist.test.ts:
если кто-то переименует ключ с одной стороны, упадёт соответствующий тест, и
уже сохранённые заметки не потеряются молча.
"""
from datetime import date
from types import SimpleNamespace

import pytest

from app.goal_checklist import AUTO_KEYS, GROUPS, KEYS, auto_done, is_auto, progress

EXPECTED_KEYS = (
    # Формулировка цели
    "written", "clarity", "first_person", "as_order", "root_cause",
    # Эффективность цели
    "specific", "measurable", "attainable", "relevant", "time_bound", "visible",
    # Планирование цели
    "responsible", "start_date", "deadline", "review", "incentives", "reward",
)

EXPECTED_AUTO = {"written", "measurable", "relevant", "visible",
                 "start_date", "deadline", "review"}


def goal(**kw) -> SimpleNamespace:
    """Пустая цель. auto_done смотрит только в поля, поэтому модель не нужна."""
    base = dict(note="", metric_id=None, target_minor=None, year_vision="",
                pinned=False, start_date=None, due_date=None, review_rule=None)
    return SimpleNamespace(**{**base, **kw})


# --- состав ---

def test_seventeen_unique_keys_in_expected_order():
    assert KEYS == EXPECTED_KEYS
    assert len(set(KEYS)) == 17


def test_auto_keys_are_seven_and_belong_to_keys():
    assert AUTO_KEYS == EXPECTED_AUTO
    assert AUTO_KEYS <= set(KEYS)


def test_groups_split_five_six_six_and_cover_everything():
    assert [len(g) for g in GROUPS.values()] == [5, 6, 6]
    assert tuple(k for group in GROUPS.values() for k in group) == KEYS


def test_is_auto():
    assert is_auto("deadline") and not is_auto("clarity")


# --- авто-условия ---

def test_written_needs_a_real_description():
    """Название есть у любой цели, иначе её не создать. Пункт имел бы смысл
    ноль, если бы отмечался по названию, поэтому смотрим на описание."""
    assert auto_done(goal(), "written") is False
    assert auto_done(goal(note="   "), "written") is False
    assert auto_done(goal(note="бегу ради выносливости"), "written") is True


def test_measurable_accepts_metric_or_amount():
    assert auto_done(goal(), "measurable") is False
    assert auto_done(goal(metric_id="m"), "measurable") is True
    assert auto_done(goal(target_minor=100000), "measurable") is True


def test_relevant_needs_the_year_vision():
    assert auto_done(goal(), "relevant") is False
    assert auto_done(goal(year_vision="  "), "relevant") is False
    assert auto_done(goal(year_vision="полгода расходов на счету"), "relevant") is True


def test_visible_follows_pinned():
    assert auto_done(goal(), "visible") is False
    assert auto_done(goal(pinned=True), "visible") is True


def test_dates_and_review_follow_their_fields():
    assert auto_done(goal(), "start_date") is False
    assert auto_done(goal(start_date=date(2026, 9, 1)), "start_date") is True
    assert auto_done(goal(), "deadline") is False
    assert auto_done(goal(due_date=date(2026, 11, 15)), "deadline") is True
    assert auto_done(goal(), "review") is False
    assert auto_done(goal(review_rule="weekly:mo"), "review") is True


@pytest.mark.parametrize("key", sorted(set(EXPECTED_KEYS) - EXPECTED_AUTO))
def test_reflective_items_are_never_auto_done(key):
    """Осознанный пункт нельзя отметить данными — только подтверждением."""
    full = goal(note="есть", metric_id="m", year_vision="есть", pinned=True,
                start_date=date(2026, 9, 1), due_date=date(2026, 11, 15),
                review_rule="weekly:mo")
    assert auto_done(full, key) is False


def test_unknown_key_is_not_done():
    assert auto_done(goal(), "нет-такого") is False


# --- прогресс ---

def test_empty_goal_has_zero_progress():
    assert progress(goal(), set()) == 0


def test_partial_progress_counts_auto_and_acknowledged():
    g = goal(due_date=date(2026, 11, 15), year_vision="видение")
    assert progress(g, {"clarity", "reward"}) == 4


def test_acknowledging_an_auto_item_does_not_count():
    """Иначе прогресс превратился бы в самооценку: галочка «Дедлайн» стояла бы
    при пустом сроке."""
    assert progress(goal(), {"deadline", "review", "visible"}) == 0


def test_fully_worked_out_goal_gives_seventeen():
    g = goal(note="есть", metric_id="m", year_vision="видение", pinned=True,
             start_date=date(2026, 9, 1), due_date=date(2026, 11, 15),
             review_rule="monthly:1")
    assert progress(g, set(EXPECTED_KEYS) - EXPECTED_AUTO) == 17


def test_unknown_acknowledged_keys_are_ignored():
    """Ключ из старой версии фронта не должен раздувать прогресс."""
    assert progress(goal(), {"нет-такого", "и-этого-нет"}) == 0
