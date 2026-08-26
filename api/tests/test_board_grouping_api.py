"""Задачи цели стоят на доске под её карточкой.

Чистая логика перестановки — в test_board_group.py; здесь проверяется, что она
действительно применяется к порядку в базе и переживает перетаскивание.
"""
BODY = {"title": "Полумарафон", "year_vision": "21 км"}


async def _board(client, name: str = "Доска") -> dict:
    b = (await client.post("/boards", json={"name": name})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str) -> dict:
    return (await client.post("/cards",
                              json={"column_id": column_id, "title": title})).json()


async def _titles(client, board: dict, column: int = 0) -> list[str]:
    cols = (await client.get(f"/boards/{board['id']}/full")).json()["columns"]
    return [c["title"] for c in cols[column]["cards"]]


async def _task_from_goal(client, goal_card_id: str, text: str) -> dict:
    cl = (await client.post(f"/cards/{goal_card_id}/checklists",
                            json={"name": "План"})).json()
    item = (await client.post(f"/checklists/{cl['id']}/items", json={"text": text})).json()
    return (await client.post(f"/items/{item['id']}/card")).json()


async def test_task_from_checklist_stands_under_its_goal(client):
    b = await _board(client)
    column = b["columns"][0]["id"]
    goal = (await client.post("/goals", json={**BODY, "column_id": column})).json()
    await _card(client, column, "Посторонняя")

    await _task_from_goal(client, goal["card_id"], "Найти тренера")

    # Без группировки задача упала бы в конец, за «Постороннюю».
    assert await _titles(client, b) == ["Полумарафон", "Найти тренера", "Посторонняя"]


async def test_goal_carries_its_tasks_when_moved_within_the_column(client):
    b = await _board(client)
    column = b["columns"][0]["id"]
    goal = (await client.post("/goals", json={**BODY, "column_id": column})).json()
    await _card(client, column, "Посторонняя")
    await _task_from_goal(client, goal["card_id"], "Найти тренера")

    r = await client.post(f"/cards/{goal['card_id']}/move",
                          json={"to_column_id": column, "to_index": 2})
    assert r.status_code == 200, r.text
    assert await _titles(client, b) == ["Посторонняя", "Полумарафон", "Найти тренера"]


async def test_task_dragged_away_returns_under_its_goal(client):
    """Цена варианта «группировка всегда»: внутри колонки задачу от цели не
    оторвать — порядок пересобирается после переноса."""
    b = await _board(client)
    column = b["columns"][0]["id"]
    goal = (await client.post("/goals", json={**BODY, "column_id": column})).json()
    await _card(client, column, "Посторонняя")
    task = await _task_from_goal(client, goal["card_id"], "Найти тренера")

    await client.post(f"/cards/{task['id']}/move",
                      json={"to_column_id": column, "to_index": 2})
    assert await _titles(client, b) == ["Полумарафон", "Найти тренера", "Посторонняя"]


async def test_task_in_another_column_keeps_its_place(client):
    """Цель осталась в «Надо», задача уехала в «В работе» — там ей не под кого
    вставать, и она живёт по общим правилам."""
    b = await _board(client)
    column, working = b["columns"][0]["id"], b["columns"][1]["id"]
    goal = (await client.post("/goals", json={**BODY, "column_id": column})).json()
    task = await _task_from_goal(client, goal["card_id"], "Найти тренера")
    await _card(client, working, "Первая в работе")

    await client.post(f"/cards/{task['id']}/move",
                      json={"to_column_id": working, "to_index": 1})
    assert await _titles(client, b, 1) == ["Первая в работе", "Найти тренера"]


async def test_move_index_points_at_the_card_the_user_sees(client):
    """Порядок хранения совпадает с показанным, поэтому индекс из
    перетаскивания попадает туда же, куда карточку уронили."""
    b = await _board(client)
    column = b["columns"][0]["id"]
    goal = (await client.post("/goals", json={**BODY, "column_id": column})).json()
    await _card(client, column, "Посторонняя")
    await _task_from_goal(client, goal["card_id"], "Найти тренера")

    shown = await _titles(client, b)
    assert shown == ["Полумарафон", "Найти тренера", "Посторонняя"]

    stray = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]["cards"][2]
    await client.post(f"/cards/{stray['id']}/move",
                      json={"to_column_id": column, "to_index": 0})
    assert await _titles(client, b) == ["Посторонняя", "Полумарафон", "Найти тренера"]
