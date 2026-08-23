from app.models import Goal

MISSING = "00000000-0000-0000-0000-000000000009"


async def _goal(session, title: str = "Полумарафон") -> Goal:
    g = Goal(title=title, year_vision="пробежать 21 км", week_target="20 км за неделю")
    session.add(g)
    await session.commit()
    return g


async def _board(client, name: str, goal_id: str | None = None) -> dict:
    b = (await client.post("/boards", json={"name": name, "goal_id": goal_id})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str) -> dict:
    return (await client.post("/cards", json={"column_id": column_id, "title": title})).json()


async def test_move_from_card_takes_title_and_goal(client, session):
    g = await _goal(session)
    b = await _board(client, "Тренировки", str(g.id))
    card = await _card(client, b["columns"][0]["id"], "Длинная пробежка")
    r = await client.post("/moves", json={"card_id": card["id"]})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["title"] == "Длинная пробежка"
    assert m["goal_id"] == str(g.id)
    assert m["card_id"] == card["id"]
    assert m["goal_week_target"] == "20 км за неделю"


async def test_move_from_card_without_goal_is_rejected(client):
    """§4.2 требует цепочку «ход → цель недели → цель года». У карточки с
    доски без цели такой цепочки нет — ходом дня она быть не может."""
    b = await _board(client, "Входящие")
    card = await _card(client, b["columns"][0]["id"], "Помыть посуду")
    r = await client.post("/moves", json={"card_id": card["id"]})
    assert r.status_code == 400 and "цел" in r.json()["detail"]


async def test_move_from_subtask_is_rejected(client, session):
    g = await _goal(session)
    b = await _board(client, "Тренировки", str(g.id))
    parent = await _card(client, b["columns"][0]["id"], "Родитель")
    sub = (await client.post("/cards", json={"parent_card_id": parent["id"],
                                             "title": "Подзадача"})).json()
    assert (await client.post("/moves", json={"card_id": sub["id"]})).status_code == 400


async def test_move_from_unknown_card(client):
    assert (await client.post("/moves", json={"card_id": MISSING})).status_code == 404


async def test_done_moves_the_card_to_done_column(client, session):
    g = await _goal(session)
    b = await _board(client, "Тренировки", str(g.id))
    card = await _card(client, b["columns"][0]["id"], "Длинная пробежка")
    m = (await client.post("/moves", json={"card_id": card["id"]})).json()
    await client.post(f"/moves/{m['id']}/done")
    got = (await client.get(f"/cards/{card['id']}")).json()
    assert got["done"] is True
    assert got["column_id"] == b["columns"][2]["id"], "карточка должна уехать в «Готово»"


async def test_done_without_card_still_works(client, session):
    """Старый путь — ход, заведённый руками по цели, без карточки."""
    g = await _goal(session)
    m = (await client.post("/moves", json={"goal_id": str(g.id), "title": "Пробежка"})).json()
    assert m["card_id"] is None
    r = await client.post(f"/moves/{m['id']}/done")
    assert r.status_code == 200 and r.json()["done"] is True


async def test_done_is_still_idempotent_with_card(client, session):
    g = await _goal(session)
    b = await _board(client, "Тренировки", str(g.id))
    card = await _card(client, b["columns"][0]["id"], "Пробежка")
    m = (await client.post("/moves", json={"card_id": card["id"]})).json()
    first = (await client.post(f"/moves/{m['id']}/done")).json()
    second = (await client.post(f"/moves/{m['id']}/done")).json()
    assert first["done_at"] == second["done_at"]


async def test_deleting_card_keeps_the_move(client, session):
    """Ход — запись о прожитом дне. Удаление карточки не должно стирать факт,
    что день был закрыт."""
    g = await _goal(session)
    b = await _board(client, "Тренировки", str(g.id))
    card = await _card(client, b["columns"][0]["id"], "Пробежка")
    m = (await client.post("/moves", json={"card_id": card["id"]})).json()
    await client.delete(f"/cards/{card['id']}")
    today = (await client.get("/moves/today")).json()
    assert today is not None and today["title"] == "Пробежка" and today["card_id"] is None


async def test_either_card_or_goal_required(client):
    assert (await client.post("/moves", json={"title": "Без всего"})).status_code == 400
