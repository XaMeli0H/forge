from sqlalchemy import func, select

from app.models import Board, BoardColumn, Card, CardComment, Goal, Label


async def _board_with_column(session) -> BoardColumn:
    b = Board(name="Доска")
    session.add(b)
    await session.commit()
    col = BoardColumn(board_id=b.id, name="Надо")
    session.add(col)
    await session.commit()
    return col


async def test_board_is_just_a_board(session):
    """Доска больше не принадлежит цели: цели живут на ней карточками."""
    session.add(Board(name="Входящие"))
    await session.commit()
    assert (await session.scalars(select(Board))).one().name == "Входящие"


async def test_card_in_column_persists(session):
    col = await _board_with_column(session)
    session.add(Card(column_id=col.id, title="Купить билеты"))
    await session.commit()
    got = (await session.scalars(select(Card))).one()
    assert got.title == "Купить билеты"
    assert got.done is False and got.priority == "none" and got.description == ""





async def test_board_delete_cascades_columns_and_cards(session):
    col = await _board_with_column(session)
    session.add(Card(column_id=col.id, title="Уедет вместе с доской"))
    await session.commit()
    await session.delete(await session.get(Board, col.board_id))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(BoardColumn)) == 0
    assert await session.scalar(select(func.count()).select_from(Card)) == 0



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
