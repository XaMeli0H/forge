import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Goal, GoalChecklistItem


async def _goal(session, title: str = "Полумарафон") -> Goal:
    g = Goal(title=title, year_vision="пробежать 21 км")
    session.add(g)
    await session.commit()
    return g


async def test_new_goal_has_empty_checklist_fields(session):
    g = await _goal(session)
    assert g.pinned is False
    assert g.start_date is None and g.review_rule is None and g.review_next_on is None


async def test_checklist_item_persists(session):
    g = await _goal(session)
    session.add(GoalChecklistItem(goal_id=g.id, key="clarity", note="перечитал вслух"))
    await session.commit()
    got = (await session.scalars(select(GoalChecklistItem))).one()
    assert got.key == "clarity" and got.note == "перечитал вслух"
    assert got.acknowledged_at is None


async def test_same_key_twice_rejected(session):
    """Составной первичный ключ: у цели ровно одна строка на пункт. Иначе
    вторая заметка по тому же пункту тихо перекрыла бы первую в выдаче."""
    g = await _goal(session)
    session.add(GoalChecklistItem(goal_id=g.id, key="clarity"))
    await session.commit()
    session.add(GoalChecklistItem(goal_id=g.id, key="clarity", note="дубль"))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_same_key_on_different_goals_is_fine(session):
    first = await _goal(session, "Первая")
    second = await _goal(session, "Вторая")
    session.add_all([GoalChecklistItem(goal_id=first.id, key="clarity"),
                     GoalChecklistItem(goal_id=second.id, key="clarity")])
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(GoalChecklistItem)) == 2


async def test_deleting_goal_removes_checklist(session):
    g = await _goal(session)
    session.add(GoalChecklistItem(goal_id=g.id, key="reward", note="поездка"))
    await session.commit()
    await session.delete(await session.get(Goal, g.id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(GoalChecklistItem)) == 0
