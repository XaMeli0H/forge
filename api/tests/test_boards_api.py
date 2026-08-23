import uuid

from app.models import Card, Goal


async def _goal(session, title: str = "Полумарафон") -> Goal:
    g = Goal(title=title, year_vision="пробежать 21 км")
    session.add(g)
    await session.commit()
    return g


async def _board(client, **body) -> dict:
    r = await client.post("/boards", json={"name": "Доска", **body})
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_board_without_goal(client):
    b = await _board(client, name="Входящие")
    assert b["name"] == "Входящие" and b["goal_id"] is None and b["goal_title"] is None


async def test_new_board_comes_with_three_columns(client):
    """Пустая доска бесполезна — новая приезжает с «Надо / В работе / Готово»,
    у последней стоит is_done."""
    b = await _board(client)
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    assert [c["name"] for c in cols] == ["Надо", "В работе", "Готово"]
    assert [c["is_done"] for c in cols] == [False, False, True]


async def test_create_board_with_goal(client, session):
    g = await _goal(session)
    b = await _board(client, goal_id=str(g.id))
    assert b["goal_id"] == str(g.id) and b["goal_title"] == "Полумарафон"


async def test_create_board_with_unknown_goal_rejected(client):
    r = await client.post("/boards", json={"name": "X",
                                           "goal_id": "00000000-0000-0000-0000-000000000001"})
    assert r.status_code == 400 and "цель" in r.json()["detail"]


async def test_blank_name_rejected(client):
    assert (await client.post("/boards", json={"name": "   "})).status_code == 400


async def test_list_filters_by_goal(client, session):
    g = await _goal(session)
    await _board(client, name="С целью", goal_id=str(g.id))
    await _board(client, name="Без цели")
    only = (await client.get(f"/boards?goal_id={g.id}")).json()
    assert [b["name"] for b in only] == ["С целью"]
    assert len((await client.get("/boards")).json()) == 2


async def test_archived_board_hidden_by_default(client):
    b = await _board(client)
    assert (await client.patch(f"/boards/{b['id']}", json={"archived": True})).status_code == 200
    assert (await client.get("/boards")).json() == []
    shown = (await client.get("/boards?include_archived=true")).json()
    assert len(shown) == 1 and shown[0]["archived"] is True


async def test_unarchive_board(client):
    b = await _board(client)
    await client.patch(f"/boards/{b['id']}", json={"archived": True})
    await client.patch(f"/boards/{b['id']}", json={"archived": False})
    assert len((await client.get("/boards")).json()) == 1


async def test_rename_and_delete_board(client):
    b = await _board(client)
    assert (await client.patch(f"/boards/{b['id']}", json={"name": "Новое"})).json()["name"] == "Новое"
    assert (await client.delete(f"/boards/{b['id']}")).status_code == 204
    assert (await client.get(f"/boards/{b['id']}/full")).status_code == 404


async def test_boards_ordered_by_sort_order(client):
    first = await _board(client, name="Первая")
    second = await _board(client, name="Вторая")
    assert first["sort_order"] == 0 and second["sort_order"] == 1
    assert [b["name"] for b in (await client.get("/boards")).json()] == ["Первая", "Вторая"]


async def test_add_rename_delete_column(client):
    b = await _board(client)
    col = (await client.post(f"/boards/{b['id']}/columns", json={"name": "Ревью"})).json()
    assert col["sort_order"] == 3 and col["is_done"] is False
    assert (await client.patch(f"/columns/{col['id']}",
                               json={"name": "Проверка", "color": "#f90"})).json()["name"] == "Проверка"
    assert (await client.delete(f"/columns/{col['id']}")).status_code == 204
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    assert len(cols) == 3


async def test_column_move_renumbers(client):
    b = await _board(client)
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    r = await client.post(f"/columns/{cols[2]['id']}/move", json={"to_index": 0})
    assert r.status_code == 200
    names = [c["name"] for c in (await client.get(f"/boards/{b['id']}/full")).json()["columns"]]
    assert names == ["Готово", "Надо", "В работе"]


async def test_archived_column_hidden_from_full(client):
    b = await _board(client)
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    await client.patch(f"/columns/{cols[0]['id']}", json={"archived": True})
    assert len((await client.get(f"/boards/{b['id']}/full")).json()["columns"]) == 2


async def test_full_returns_cards_with_counters(client, session):
    b = await _board(client)
    col = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]
    parent = Card(column_id=uuid.UUID(col["id"]), title="Родитель", sort_order=0)
    session.add(parent)
    await session.commit()
    session.add_all([
        Card(parent_card_id=parent.id, title="Готовая подзадача", done=True),
        Card(parent_card_id=parent.id, title="Ещё не сделана"),
    ])
    await session.commit()
    cards = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]["cards"]
    assert len(cards) == 1, "подзадачи не должны появляться на доске отдельными карточками"
    assert cards[0]["subtask_done"] == 1 and cards[0]["subtask_total"] == 2
    assert cards[0]["comment_count"] == 0 and cards[0]["attachment_count"] == 0
    assert cards[0]["labels"] == []


async def test_wip_limit_warns_but_does_not_block(client, session):
    """Превышение подсвечивается, но ничего не запрещает — это личное
    приложение, а не корпоративный процесс."""
    b = await _board(client)
    col = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]
    await client.patch(f"/columns/{col['id']}", json={"wip_limit": 1})
    session.add_all([Card(column_id=uuid.UUID(col["id"]), title="Раз", sort_order=0),
                     Card(column_id=uuid.UUID(col["id"]), title="Два", sort_order=1)])
    await session.commit()
    got = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]
    assert got["card_count"] == 2 and got["over_limit"] is True


async def test_column_without_limit_is_never_over(client, session):
    b = await _board(client)
    col = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]
    session.add(Card(column_id=uuid.UUID(col["id"]), title="Одна", sort_order=0))
    await session.commit()
    assert (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]["over_limit"] is False


async def test_missing_board_is_404(client):
    r = await client.get("/boards/00000000-0000-0000-0000-000000000009/full")
    assert r.status_code == 404
