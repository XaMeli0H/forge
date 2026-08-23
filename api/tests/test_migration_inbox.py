"""Перенос старых «Задач» в доску «Входящие».

Логика лежит функцией на Core SQL (app/inbox_migration.py), а alembic-ревизия
0012 её просто вызывает: так перенос можно прогнать тестом, а не надеяться,
что миграция когда-нибудь отработает верно на живых данных.
"""
from datetime import date, datetime, timezone

from sqlalchemy import func, select

from app.inbox_migration import INBOX_NAME, migrate_tasks_to_inbox
from app.models import Board, BoardColumn, Card, Task


async def _run(session) -> int:
    conn = await session.connection()
    return await conn.run_sync(migrate_tasks_to_inbox)


async def _board_columns(session) -> list[BoardColumn]:
    board = (await session.scalars(select(Board).where(Board.name == INBOX_NAME))).one()
    return list(await session.scalars(
        select(BoardColumn).where(BoardColumn.board_id == board.id).order_by(BoardColumn.sort_order)))


async def test_creates_inbox_board_with_three_columns(session):
    await _run(session)
    board = (await session.scalars(select(Board).where(Board.name == INBOX_NAME))).one()
    assert board.goal_id is None, "у «Входящих» нет цели — иначе она попала бы в список целей"
    cols = await _board_columns(session)
    assert [c.name for c in cols] == ["Надо", "В работе", "Готово"]
    assert [c.is_done for c in cols] == [False, False, True]


async def test_open_task_becomes_card_in_first_column(session):
    session.add(Task(title="Позвонить в банк", note="по поводу лимита",
                     due_date=date(2026, 9, 1)))
    await session.commit()
    assert await _run(session) == 1
    cols = await _board_columns(session)
    card = (await session.scalars(select(Card).where(Card.column_id == cols[0].id))).one()
    assert card.title == "Позвонить в банк"
    assert card.description == "по поводу лимита"
    assert card.due_date == date(2026, 9, 1)
    assert card.done is False


async def test_done_task_lands_in_done_column(session):
    closed = datetime(2026, 8, 1, 12, 0, tzinfo=timezone.utc)
    session.add(Task(title="Уже сделано", done=True, done_at=closed))
    await session.commit()
    await _run(session)
    cols = await _board_columns(session)
    card = (await session.scalars(select(Card).where(Card.column_id == cols[2].id))).one()
    assert card.title == "Уже сделано" and card.done is True
    assert card.done_at == closed


async def test_cards_are_numbered_from_zero_within_column(session):
    session.add_all([Task(title="Раз"), Task(title="Два"), Task(title="Три", done=True)])
    await session.commit()
    await _run(session)
    cols = await _board_columns(session)
    open_cards = list(await session.scalars(
        select(Card).where(Card.column_id == cols[0].id).order_by(Card.sort_order)))
    assert [c.sort_order for c in open_cards] == [0, 1]
    done_cards = list(await session.scalars(select(Card).where(Card.column_id == cols[2].id)))
    assert [c.sort_order for c in done_cards] == [0]


async def test_second_run_changes_nothing(session):
    """Alembic не гоняет ревизию дважды, но миграцию могут позвать руками —
    и повторный прогон не должен удваивать задачи."""
    session.add(Task(title="Одна"))
    await session.commit()
    assert await _run(session) == 1
    assert await _run(session) == 0
    assert await session.scalar(select(func.count()).select_from(Card)) == 1
    assert await session.scalar(select(func.count()).select_from(Board)) == 1


async def test_original_tasks_table_untouched(session):
    """Таблица tasks остаётся страховкой: убедиться, что всё перенеслось,
    можно только сравнив с оригиналом."""
    session.add(Task(title="Останусь и там"))
    await session.commit()
    await _run(session)
    assert await session.scalar(select(func.count()).select_from(Task)) == 1


async def test_no_tasks_still_creates_board(session):
    """Доска нужна даже на чистой базе — иначе новому пользователю некуда
    класть входящее."""
    assert await _run(session) == 0
    assert await session.scalar(select(func.count()).select_from(Board)) == 1
