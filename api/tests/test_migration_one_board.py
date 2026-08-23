"""Переезд на одну доску: цели становятся карточками, подзадачи — чек-листами.

Тест сам восстанавливает «старый мир» сырым SQL — колонки cards.parent_card_id
и boards.goal_id, которые миграция читает и потом удаляет. Полагаться на
текущие модели тут нельзя: они описывают состояние уже после переезда.
"""
import uuid

import sqlalchemy as sa
from sqlalchemy import func, select

from app.models import Board, BoardColumn, Card, CardChecklist, ChecklistItem, Goal
from app.one_board_migration import migrate_to_one_board

INBOX = "Входящие"


async def _legacy_schema(session) -> None:
    """Вернуть колонки, которых в моделях уже нет, — как в базе до переезда."""
    conn = await session.connection()
    # Без внешних ключей: миграции нужны только значения, а FK на goals
    # мешал бы фикстуре уронить таблицы перед следующим тестом.
    await conn.execute(sa.text(
        "alter table cards add column if not exists parent_card_id uuid"))
    await conn.execute(sa.text(
        "alter table boards add column if not exists goal_id uuid"))
    # В старом мире подзадача лежала без колонки — CHECK разрешал ровно одно
    # из двух. Снимаем NOT NULL, чтобы её вообще можно было вставить.
    await conn.execute(sa.text("alter table cards alter column column_id drop not null"))


async def _board(session, name: str, goal_id=None) -> Board:
    b = Board(name=name)
    session.add(b)
    await session.commit()
    if goal_id is not None:
        conn = await session.connection()
        await conn.execute(sa.text("update boards set goal_id = :g where id = :b"),
                           {"g": goal_id, "b": b.id})
        await session.commit()
    for i, (col, is_done) in enumerate(
            [("Надо", False), ("В работе", False), ("Готово", True)]):
        session.add(BoardColumn(board_id=b.id, name=col, sort_order=i, is_done=is_done))
    await session.commit()
    return b


async def _columns(session, board_id) -> list[BoardColumn]:
    return list(await session.scalars(
        select(BoardColumn).where(BoardColumn.board_id == board_id)
        .order_by(BoardColumn.sort_order)))


async def _goal(session, title: str = "Полумарафон", **kw) -> Goal:
    g = Goal(title=title, year_vision="21 км", **kw)
    session.add(g)
    await session.commit()
    return g


async def _run(session) -> None:
    conn = await session.connection()
    await conn.run_sync(migrate_to_one_board)
    await session.commit()


async def _card_of(session, goal: Goal) -> Card:
    await session.refresh(goal)
    return await session.get(Card, goal.card_id)


# --- цели становятся карточками ---

async def test_goal_gets_a_card_on_its_own_board(session):
    await _legacy_schema(session)
    g = await _goal(session, note="бегу ради выносливости")
    b = await _board(session, "Тренировки", goal_id=g.id)
    await _run(session)

    card = await _card_of(session, g)
    assert card is not None
    assert card.title == "Полумарафон" and card.description == "бегу ради выносливости"
    assert card.column_id == (await _columns(session, b.id))[0].id, "первая рабочая колонка"
    assert card.goal_id is None, "карточка-цель не служит цели, она ею является"


async def test_goal_dates_move_to_the_card(session):
    from datetime import date
    await _legacy_schema(session)
    g = await _goal(session, due_date=date(2026, 11, 15), start_date=date(2026, 9, 1))
    await _board(session, "Тренировки", goal_id=g.id)
    await _run(session)
    card = await _card_of(session, g)
    assert card.due_date == date(2026, 11, 15) and card.start_date == date(2026, 9, 1)


async def test_goal_without_boards_lands_in_inbox(session):
    await _legacy_schema(session)
    g = await _goal(session)
    inbox = await _board(session, INBOX)
    await _run(session)
    card = await _card_of(session, g)
    assert card.column_id == (await _columns(session, inbox.id))[0].id


async def test_goal_with_two_boards_uses_the_first(session):
    await _legacy_schema(session)
    g = await _goal(session)
    first = await _board(session, "Первая", goal_id=g.id)
    await _board(session, "Вторая", goal_id=g.id)
    await _run(session)
    card = await _card_of(session, g)
    assert card.column_id in [c.id for c in await _columns(session, first.id)]


# --- задачи получают цель ---

async def test_cards_on_a_goal_board_start_serving_that_goal(session):
    await _legacy_schema(session)
    g = await _goal(session)
    b = await _board(session, "Тренировки", goal_id=g.id)
    col = (await _columns(session, b.id))[0]
    task = Card(column_id=col.id, title="Длинная пробежка")
    session.add(task)
    await session.commit()
    await _run(session)
    await session.refresh(task)
    assert task.goal_id == g.id


async def test_cards_on_a_goalless_board_stay_free(session):
    await _legacy_schema(session)
    inbox = await _board(session, INBOX)
    col = (await _columns(session, inbox.id))[0]
    task = Card(column_id=col.id, title="Вынести стекло")
    session.add(task)
    await session.commit()
    await _run(session)
    await session.refresh(task)
    assert task.goal_id is None


# --- подзадачи становятся чек-листом ---

async def test_subtasks_become_a_checklist(session):
    await _legacy_schema(session)
    inbox = await _board(session, INBOX)
    col = (await _columns(session, inbox.id))[0]
    parent = Card(column_id=col.id, title="Родитель")
    session.add(parent)
    await session.commit()

    conn = await session.connection()
    for i, (text, done) in enumerate([("Зарядить часы", True), ("Взять гель", False)]):
        await conn.execute(sa.text(
            "insert into cards (id, parent_card_id, title, description, priority,"
            " done, sort_order) values (:id, :p, :t, '', 'none', :d, :o)"),
            {"id": uuid.uuid4(), "p": parent.id, "t": text, "d": done, "o": i})
    await session.commit()

    await _run(session)

    cl = (await session.scalars(select(CardChecklist))).one()
    assert cl.card_id == parent.id and cl.name == "Подзадачи"
    items = list(await session.scalars(
        select(ChecklistItem).order_by(ChecklistItem.sort_order)))
    assert [(i.text, i.done) for i in items] == [("Зарядить часы", True), ("Взять гель", False)]


async def test_card_without_subtasks_gets_no_checklist(session):
    """Пустой чек-лист «Подзадачи» на каждой карточке был бы мусором."""
    await _legacy_schema(session)
    inbox = await _board(session, INBOX)
    col = (await _columns(session, inbox.id))[0]
    session.add(Card(column_id=col.id, title="Одиночка"))
    await session.commit()
    await _run(session)
    assert await session.scalar(select(func.count()).select_from(CardChecklist)) == 0


# --- итоговое состояние схемы ---

async def test_legacy_columns_are_gone(session):
    await _legacy_schema(session)
    await _board(session, INBOX)
    await _run(session)
    conn = await session.connection()
    left = (await conn.execute(sa.text(
        "select column_name from information_schema.columns"
        " where (table_name='cards' and column_name='parent_card_id')"
        "    or (table_name='boards' and column_name='goal_id')"))).all()
    assert left == [], "старые колонки должны исчезнуть вместе с иерархией"


async def test_second_run_changes_nothing(session):
    await _legacy_schema(session)
    g = await _goal(session)
    await _board(session, "Тренировки", goal_id=g.id)
    await _run(session)
    await _run(session)
    assert await session.scalar(select(func.count()).select_from(Card)) == 1
    assert await session.scalar(select(func.count()).select_from(Goal)) == 1
