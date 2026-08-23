import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Board, BoardColumn, Card, CardComment, Goal, Label


async def _board_with_column(session, *, goal: Goal | None = None) -> BoardColumn:
    b = Board(goal_id=goal.id if goal else None, name="Доска")
    session.add(b)
    await session.commit()
    col = BoardColumn(board_id=b.id, name="Надо")
    session.add(col)
    await session.commit()
    return col


async def test_board_lives_without_goal(session):
    """Доска «Входящие» не висит ни на какой цели — goal_id nullable."""
    session.add(Board(name="Входящие"))
    await session.commit()
    assert (await session.scalars(select(Board))).one().goal_id is None


async def test_card_in_column_persists(session):
    col = await _board_with_column(session)
    session.add(Card(column_id=col.id, title="Купить билеты"))
    await session.commit()
    got = (await session.scalars(select(Card))).one()
    assert got.title == "Купить билеты"
    assert got.done is False and got.priority == "none" and got.description == ""


async def test_subtask_has_parent_and_no_column(session):
    col = await _board_with_column(session)
    parent = Card(column_id=col.id, title="Родитель")
    session.add(parent)
    await session.commit()
    session.add(Card(parent_card_id=parent.id, title="Подзадача"))
    await session.commit()
    sub = (await session.scalars(select(Card).where(Card.title == "Подзадача"))).one()
    assert sub.column_id is None and sub.parent_card_id == parent.id


async def test_card_with_both_column_and_parent_rejected(session):
    """CHECK «колонка XOR родитель» — иначе подзадача попала бы и на доску,
    и внутрь родителя, и «где карточка» перестало бы иметь один ответ."""
    col = await _board_with_column(session)
    parent = Card(column_id=col.id, title="Родитель")
    session.add(parent)
    await session.commit()
    session.add(Card(column_id=col.id, parent_card_id=parent.id, title="И там, и там"))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_card_without_column_and_parent_rejected(session):
    session.add(Card(title="Ничья карточка"))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def test_board_delete_cascades_columns_and_cards(session):
    col = await _board_with_column(session)
    session.add(Card(column_id=col.id, title="Уедет вместе с доской"))
    await session.commit()
    await session.delete(await session.get(Board, col.board_id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(BoardColumn)) == 0
    assert await session.scalar(select(func.count()).select_from(Card)) == 0


async def test_goal_delete_cascades_boards(session):
    g = Goal(title="Полумарафон", year_vision="пробежать 21 км")
    session.add(g)
    await session.commit()
    await _board_with_column(session, goal=g)
    await session.delete(await session.get(Goal, g.id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(Board)) == 0
    assert await session.scalar(select(func.count()).select_from(BoardColumn)) == 0


async def test_card_delete_cascades_comments(session):
    col = await _board_with_column(session)
    c = Card(column_id=col.id, title="С комментарием")
    session.add(c)
    await session.commit()
    session.add(CardComment(card_id=c.id, body="первый"))
    await session.commit()
    await session.delete(await session.get(Card, c.id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(CardComment)) == 0


async def test_subtask_cascades_from_parent(session):
    col = await _board_with_column(session)
    parent = Card(column_id=col.id, title="Родитель")
    session.add(parent)
    await session.commit()
    session.add(Card(parent_card_id=parent.id, title="Подзадача"))
    await session.commit()
    await session.delete(await session.get(Card, parent.id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(Card)) == 0


async def test_label_is_global(session):
    """Метки не привязаны к цели: досок без цели иначе не покрасить."""
    session.add(Label(name="срочно", color="#e11"))
    await session.commit()
    assert (await session.scalars(select(Label))).one().name == "срочно"


async def test_goal_gets_board_fields(session):
    g = Goal(title="Цель", year_vision="видение")
    session.add(g)
    await session.commit()
    assert g.color == "" and g.sort_order == 0 and g.archived_at is None
