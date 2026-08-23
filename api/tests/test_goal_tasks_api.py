"""Задачи добавляются в саму цель, а не в её доску.

Доска с колонками — способ посмотреть на задачи, а не то, о чём надо думать
при добавлении. Раньше, чтобы завести задачу под цель, требовалось сообразить,
что у цели должна быть доска, найти её и нажать «+ Карточка».
"""
from sqlalchemy import func, select

from app.models import Board, BoardColumn, Card

MISSING = "00000000-0000-0000-0000-000000000009"


async def _goal(client, title: str = "Полумарафон") -> dict:
    r = await client.post("/goals", json={"title": title, "year_vision": "21 км"})
    assert r.status_code == 201, r.text
    return r.json()


async def _task(client, goal_id: str, title: str = "Длинная пробежка"):
    return await client.post(f"/goals/{goal_id}/tasks", json={"title": title})


async def _board_of(client, goal_id: str) -> dict:
    boards = (await client.get(f"/boards?goal_id={goal_id}")).json()
    assert len(boards) == 1, boards
    return (await client.get(f"/boards/{boards[0]['id']}/full")).json()


async def test_first_task_creates_the_board(client):
    """У новой цели доски нет. Задача не должна упираться в это."""
    g = await _goal(client)
    r = await _task(client, g["id"])
    assert r.status_code == 201, r.text
    board = await _board_of(client, g["id"])
    assert board["name"] == "Полумарафон", "доска называется как цель"
    assert [c["name"] for c in board["columns"]] == ["Надо", "В работе", "Готово"]


async def test_task_lands_in_the_first_working_column(client):
    g = await _goal(client)
    await _task(client, g["id"])
    board = await _board_of(client, g["id"])
    assert [c["title"] for c in board["columns"][0]["cards"]] == ["Длинная пробежка"]
    assert board["columns"][2]["cards"] == [], "не в «Готово»"


async def test_second_task_reuses_the_same_board(client, session):
    g = await _goal(client)
    await _task(client, g["id"], "Первая")
    await _task(client, g["id"], "Вторая")
    assert await session.scalar(select(func.count()).select_from(Board)) == 1
    board = await _board_of(client, g["id"])
    assert [c["title"] for c in board["columns"][0]["cards"]] == ["Первая", "Вторая"]


async def test_existing_board_is_used_as_is(client):
    """Доска уже заведена руками — задача идёт в неё, а не в новую."""
    g = await _goal(client)
    made = (await client.post("/boards", json={"name": "Тренировки",
                                               "goal_id": g["id"]})).json()
    await _task(client, g["id"])
    boards = (await client.get(f"/boards?goal_id={g['id']}")).json()
    assert [b["id"] for b in boards] == [made["id"]]


async def test_board_without_live_columns_gets_one(client):
    """Все колонки удалили — задаче всё равно нужно куда-то лечь."""
    g = await _goal(client)
    made = (await client.post("/boards", json={"name": "Пустая",
                                               "goal_id": g["id"]})).json()
    for col in (await client.get(f"/boards/{made['id']}/full")).json()["columns"]:
        await client.delete(f"/columns/{col['id']}")
    r = await _task(client, g["id"])
    assert r.status_code == 201
    board = (await client.get(f"/boards/{made['id']}/full")).json()
    assert [c["name"] for c in board["columns"]] == ["Надо"]
    assert [c["title"] for c in board["columns"][0]["cards"]] == ["Длинная пробежка"]


async def test_board_with_only_done_column_gets_a_working_one(client, session):
    """Единственная колонка — «Готово». Новая задача не должна рождаться
    выполненной."""
    g = await _goal(client)
    made = (await client.post("/boards", json={"name": "Только готово",
                                               "goal_id": g["id"]})).json()
    cols = (await client.get(f"/boards/{made['id']}/full")).json()["columns"]
    for col in cols[:2]:
        await client.delete(f"/columns/{col['id']}")
    await _task(client, g["id"])
    card = (await session.scalars(select(Card))).one()
    assert card.done is False
    column = await session.get(BoardColumn, card.column_id)
    assert column.is_done is False


async def test_task_is_visible_in_search_by_goal(client):
    g = await _goal(client)
    await _task(client, g["id"])
    found = (await client.get(f"/cards?goal_id={g['id']}")).json()
    assert [c["title"] for c in found] == ["Длинная пробежка"]
    assert found[0]["goal_title"] == "Полумарафон"


async def test_response_is_the_card(client):
    g = await _goal(client)
    card = (await _task(client, g["id"])).json()
    assert card["title"] == "Длинная пробежка"
    assert card["goal_title"] == "Полумарафон"
    assert card["done"] is False


async def test_blank_title_rejected(client, session):
    g = await _goal(client)
    r = await client.post(f"/goals/{g['id']}/tasks", json={"title": "   "})
    assert r.status_code == 400
    assert await session.scalar(select(func.count()).select_from(Board)) == 0, \
        "неудачная задача не должна оставлять после себя пустую доску"


async def test_unknown_goal_is_404(client):
    assert (await client.post(f"/goals/{MISSING}/tasks",
                              json={"title": "X"})).status_code == 404


async def test_archived_board_is_not_reused(client, session):
    """Доску убрали в архив — новая задача заводит живую, а не воскрешает её."""
    g = await _goal(client)
    made = (await client.post("/boards", json={"name": "Старая",
                                               "goal_id": g["id"]})).json()
    await client.patch(f"/boards/{made['id']}", json={"archived": True})
    await _task(client, g["id"])
    live = (await client.get(f"/boards?goal_id={g['id']}")).json()
    assert len(live) == 1 and live[0]["id"] != made["id"]
    assert await session.scalar(select(func.count()).select_from(Board)) == 2
