"""Модель одной доски: цель — довесок к карточке, чек-листы вместо подзадач.

Инвариант двух ссылок: goals.card_id — «какая карточка является целью»,
cards.goal_id — «какой цели карточка служит». У самой карточки-цели goal_id
пустой: она не служит цели, она ею является.
"""
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Board, BoardColumn, Card, CardChecklist, ChecklistItem, Goal


async def _column(session) -> BoardColumn:
    b = Board(name="Доска")
    session.add(b)
    await session.commit()
    col = BoardColumn(board_id=b.id, name="Надо")
    session.add(col)
    await session.commit()
    return col


async def _card(session, title: str = "Карточка") -> Card:
    col = await _column(session)
    c = Card(column_id=col.id, title=title)
    session.add(c)
    await session.commit()
    return c


async def _goal_card(session, title: str = "Полумарафон") -> tuple[Card, Goal]:
    """Карточка сначала, цель следом — ссылки образуют цикл, порядок важен."""
    card = await _card(session, title)
    g = Goal(title=title, year_vision="21 км", card_id=card.id)
    session.add(g)
    await session.commit()
    return card, g


# --- чек-листы ---

async def test_checklist_with_items_persists(session):
    card = await _card(session)
    cl = CardChecklist(card_id=card.id, name="SMART")
    session.add(cl)
    await session.commit()
    session.add_all([ChecklistItem(checklist_id=cl.id, text="S — конкретная", sort_order=0),
                     ChecklistItem(checklist_id=cl.id, text="M — измеримая", sort_order=1)])
    await session.commit()
    items = list(await session.scalars(
        select(ChecklistItem).order_by(ChecklistItem.sort_order)))
    assert [i.text for i in items] == ["S — конкретная", "M — измеримая"]
    assert items[0].done is False and items[0].generated_card_id is None


async def test_deleting_card_removes_its_checklists(session):
    card = await _card(session)
    cl = CardChecklist(card_id=card.id, name="SMART")
    session.add(cl)
    await session.commit()
    session.add(ChecklistItem(checklist_id=cl.id, text="пункт"))
    await session.commit()
    await session.delete(await session.get(Card, card.id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(CardChecklist)) == 0
    assert await session.scalar(select(func.count()).select_from(ChecklistItem)) == 0


async def test_one_item_generates_only_one_card(session):
    """UNIQUE на generated_card_id: из одного пункта не должно расти две
    карточки, иначе связь «пункт ↔ задача» перестаёт быть однозначной."""
    card = await _card(session)
    made = await _card(session, "Сгенерированная")
    cl = CardChecklist(card_id=card.id, name="SMART")
    session.add(cl)
    await session.commit()
    session.add(ChecklistItem(checklist_id=cl.id, text="первый", generated_card_id=made.id))
    await session.commit()
    session.add(ChecklistItem(checklist_id=cl.id, text="второй", generated_card_id=made.id))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_deleting_generated_card_keeps_the_item(session):
    """SET NULL, а не CASCADE: удалил задачу — пункт остаётся, просто снова
    становится обычным."""
    card = await _card(session)
    made = await _card(session, "Сгенерированная")
    cl = CardChecklist(card_id=card.id, name="SMART")
    session.add(cl)
    await session.commit()
    session.add(ChecklistItem(checklist_id=cl.id, text="пункт", generated_card_id=made.id))
    await session.commit()
    await session.delete(await session.get(Card, made.id))
    await session.commit()
    item = (await session.scalars(select(ChecklistItem))).one()
    assert item.text == "пункт" and item.generated_card_id is None


# --- цель и карточка ---

async def test_goal_hangs_on_a_card(session):
    card, g = await _goal_card(session)
    assert g.card_id == card.id
    assert card.goal_id is None, "карточка-цель не служит цели, она ею является"


async def test_two_goals_cannot_share_one_card(session):
    card, _ = await _goal_card(session)
    session.add(Goal(title="Вторая", year_vision="что-то", card_id=card.id))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_deleting_goal_card_deletes_the_goal(session):
    """Цель без карточки в новой модели не существует."""
    card, _ = await _goal_card(session)
    await session.delete(await session.get(Card, card.id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(Goal)) == 0


async def test_task_serves_a_goal(session):
    _, g = await _goal_card(session)
    task = await _card(session, "Длинная пробежка")
    task.goal_id = g.id
    await session.commit()
    assert (await session.get(Card, task.id)).goal_id == g.id


async def test_deleting_goal_only_clears_the_link_on_tasks(session):
    card, g = await _goal_card(session)
    task = await _card(session, "Длинная пробежка")
    task.goal_id = g.id
    await session.commit()
    # Удаляем именно цель, а не её карточку.
    await session.delete(await session.get(Goal, g.id))
    await session.commit()
    # refresh обязателен: SET NULL сработал в базе, но фикстура держит сессию
    # с expire_on_commit=False, и без обновления мы прочитали бы объект из
    # карты идентичности — то есть состояние до удаления.
    await session.refresh(task)
    assert task.goal_id is None
    assert await session.get(Card, task.id) is not None
