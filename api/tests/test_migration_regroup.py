"""Бэкфилл 0016: карточки, лёгшие на доски до группировки, встают под целями."""
from sqlalchemy import select

from app import daytime
from app.board_regroup_migration import regroup_all_columns
from app.models import Board, BoardColumn, Card, Goal


async def _board_with_column(session) -> BoardColumn:
    b = Board(name="Доска")
    session.add(b)
    await session.commit()
    col = BoardColumn(board_id=b.id, name="Надо", sort_order=0)
    session.add(col)
    await session.commit()
    return col


async def _card(session, col: BoardColumn, title: str, order: int, goal_id=None) -> Card:
    c = Card(column_id=col.id, title=title, sort_order=order, goal_id=goal_id)
    session.add(c)
    await session.commit()
    return c


async def _goal_card(session, col: BoardColumn, order: int) -> tuple[Goal, Card]:
    card = await _card(session, col, "Полумарафон", order)
    g = Goal(title="Полумарафон", year_vision="21 км", card_id=card.id)
    session.add(g)
    await session.commit()
    return g, card


async def _run(session) -> int:
    conn = await session.connection()
    changed = await conn.run_sync(regroup_all_columns)
    await session.commit()
    return changed


async def _titles(session, col: BoardColumn) -> list[str]:
    return list(await session.scalars(
        select(Card.title).where(Card.column_id == col.id)
        .order_by(Card.sort_order, Card.created_at)))


async def _live_titles(session, col: BoardColumn) -> list[str]:
    """Так колонку читает доска: архивные карточки в неё не попадают."""
    return list(await session.scalars(
        select(Card.title)
        .where(Card.column_id == col.id, Card.archived_at.is_(None))
        .order_by(Card.sort_order, Card.created_at)))


async def test_old_tasks_move_under_their_goal(session):
    col = await _board_with_column(session)
    goal, _ = await _goal_card(session, col, 0)
    await _card(session, col, "Посторонняя", 1)
    await _card(session, col, "Найти тренера", 2, goal_id=goal.id)

    assert await _run(session) == 1
    assert await _titles(session, col) == ["Полумарафон", "Найти тренера", "Посторонняя"]


async def test_second_run_changes_nothing(session):
    col = await _board_with_column(session)
    goal, _ = await _goal_card(session, col, 0)
    await _card(session, col, "Найти тренера", 1, goal_id=goal.id)
    await _card(session, col, "Посторонняя", 2)

    assert await _run(session) == 0
    assert await _titles(session, col) == ["Полумарафон", "Найти тренера", "Посторонняя"]


async def test_archived_card_is_left_out_of_the_grouping(session):
    """Архивная карточка из нумерации выпадает — ровно как в column_card_ids,
    иначе она заняла бы место внутри группы, которого на доске не видно."""
    col = await _board_with_column(session)
    goal, _ = await _goal_card(session, col, 0)
    hidden = await _card(session, col, "Спрятанная", 1, goal_id=goal.id)
    hidden.archived_at = daytime.now()
    await session.commit()
    await _card(session, col, "Посторонняя", 2)
    await _card(session, col, "Найти тренера", 3, goal_id=goal.id)

    await _run(session)
    assert await _live_titles(session, col) == [
        "Полумарафон", "Найти тренера", "Посторонняя"]
    await session.refresh(hidden)
    assert hidden.sort_order == 1
