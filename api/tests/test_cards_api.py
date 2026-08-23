from app.models import Goal

MISSING = "00000000-0000-0000-0000-000000000009"


async def _board(client, name: str = "Доска", **body) -> dict:
    b = (await client.post("/boards", json={"name": name, **body})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str, **body) -> dict:
    r = await client.post("/cards", json={"column_id": column_id, "title": title, **body})
    assert r.status_code == 201, r.text
    return r.json()


async def _titles(client, board: dict, column_index: int) -> list[str]:
    cols = (await client.get(f"/boards/{board['id']}/full")).json()["columns"]
    return [c["title"] for c in cols[column_index]["cards"]]


async def test_create_card_in_column(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Купить билеты", description="через сайт")
    assert c["title"] == "Купить билеты" and c["description"] == "через сайт"
    assert c["done"] is False and c["priority"] == "none" and c["sort_order"] == 0


async def test_cards_get_incrementing_sort_order(client):
    b = await _board(client)
    col = b["columns"][0]["id"]
    first = await _card(client, col, "Раз")
    second = await _card(client, col, "Два")
    assert (first["sort_order"], second["sort_order"]) == (0, 1)
    assert await _titles(client, b, 0) == ["Раз", "Два"]


async def test_blank_title_rejected(client):
    b = await _board(client)
    r = await client.post("/cards", json={"column_id": b["columns"][0]["id"], "title": "  "})
    assert r.status_code == 400


async def test_card_needs_column_or_parent(client):
    assert (await client.post("/cards", json={"title": "Ничья"})).status_code == 400


async def test_card_cannot_have_both_column_and_parent(client):
    b = await _board(client)
    col = b["columns"][0]["id"]
    parent = await _card(client, col, "Родитель")
    r = await client.post("/cards", json={"column_id": col, "parent_card_id": parent["id"],
                                          "title": "И там, и там"})
    assert r.status_code == 400


async def test_subtask_of_subtask_rejected(client):
    """Ровно один уровень вложенности: дерево произвольной глубины в личном
    планировщике только запутывает, а доске всё равно нечем его показать."""
    b = await _board(client)
    parent = await _card(client, b["columns"][0]["id"], "Родитель")
    sub = (await client.post("/cards", json={"parent_card_id": parent["id"],
                                             "title": "Подзадача"})).json()
    r = await client.post("/cards", json={"parent_card_id": sub["id"], "title": "Внучка"})
    assert r.status_code == 400 and "подзадач" in r.json()["detail"]


async def test_unknown_column_rejected(client):
    r = await client.post("/cards", json={"column_id": MISSING, "title": "X"})
    assert r.status_code == 400


async def test_bad_priority_rejected(client):
    b = await _board(client)
    r = await client.post("/cards", json={"column_id": b["columns"][0]["id"],
                                          "title": "X", "priority": "срочно-важно"})
    assert r.status_code == 400


async def test_get_card_exposes_board_and_goal(client, session):
    g = Goal(title="Полумарафон", year_vision="21 км")
    session.add(g)
    await session.commit()
    b = await _board(client, name="Тренировки", goal_id=str(g.id))
    c = await _card(client, b["columns"][0]["id"], "Длинная пробежка")
    got = (await client.get(f"/cards/{c['id']}")).json()
    assert got["board_name"] == "Тренировки" and got["goal_title"] == "Полумарафон"
    assert got["subtasks"] == []


async def test_patch_card_fields(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Старое")
    r = await client.patch(f"/cards/{c['id']}", json={"title": "Новое", "priority": "high",
                                                      "due_date": "2026-09-01"})
    assert r.status_code == 200
    assert r.json()["title"] == "Новое" and r.json()["priority"] == "high"
    assert r.json()["due_date"] == "2026-09-01"


async def test_patch_can_clear_due_date(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Со сроком", due_date="2026-09-01")
    assert (await client.patch(f"/cards/{c['id']}", json={"due_date": None})).json()["due_date"] is None


async def test_archive_hides_card_from_board(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "В архив")
    await client.patch(f"/cards/{c['id']}", json={"archived": True})
    assert await _titles(client, b, 0) == []
    await client.patch(f"/cards/{c['id']}", json={"archived": False})
    assert await _titles(client, b, 0) == ["В архив"]


async def test_delete_card(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Удалить")
    assert (await client.delete(f"/cards/{c['id']}")).status_code == 204
    assert (await client.get(f"/cards/{c['id']}")).status_code == 404


async def test_move_within_column(client):
    b = await _board(client)
    col = b["columns"][0]["id"]
    first = await _card(client, col, "Раз")
    await _card(client, col, "Два")
    await _card(client, col, "Три")
    r = await client.post(f"/cards/{first['id']}/move", json={"to_column_id": col, "to_index": 2})
    assert r.status_code == 200
    assert [c["title"] for c in r.json()[0]["cards"]] == ["Два", "Три", "Раз"]
    assert await _titles(client, b, 0) == ["Два", "Три", "Раз"]


async def test_move_returns_both_columns(client):
    """Ответ отдаёт обе затронутые колонки целиком: фронт кладёт их в кэш
    как есть и не достраивает состояние догадками."""
    b = await _board(client)
    src, dst = b["columns"][0]["id"], b["columns"][1]["id"]
    c = await _card(client, src, "Переезжает")
    body = (await client.post(f"/cards/{c['id']}/move",
                              json={"to_column_id": dst, "to_index": 0})).json()
    assert {col["id"] for col in body} == {src, dst}
    by_id = {col["id"]: col for col in body}
    assert by_id[src]["cards"] == [] and [x["title"] for x in by_id[dst]["cards"]] == ["Переезжает"]


async def test_move_into_empty_column_puts_card_there(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Одинокая")
    await client.post(f"/cards/{c['id']}/move",
                      json={"to_column_id": b["columns"][2]["id"], "to_index": 0})
    assert await _titles(client, b, 2) == ["Одинокая"]


async def test_move_to_same_place_is_ok(client):
    """Двойной тап на телефоне не должен ничего ломать."""
    b = await _board(client)
    col = b["columns"][0]["id"]
    c = await _card(client, col, "На месте")
    r = await client.post(f"/cards/{c['id']}/move", json={"to_column_id": col, "to_index": 0})
    assert r.status_code == 200
    assert await _titles(client, b, 0) == ["На месте"]


async def test_move_index_past_end_clamps(client):
    b = await _board(client)
    col = b["columns"][0]["id"]
    await _card(client, col, "Раз")
    c = await _card(client, col, "Два")
    await client.post(f"/cards/{c['id']}/move", json={"to_column_id": col, "to_index": 99})
    assert await _titles(client, b, 0) == ["Раз", "Два"]


async def test_move_into_done_column_marks_done(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Сделаю")
    await client.post(f"/cards/{c['id']}/move",
                      json={"to_column_id": b["columns"][2]["id"], "to_index": 0})
    got = (await client.get(f"/cards/{c['id']}")).json()
    assert got["done"] is True and got["done_at"] is not None


async def test_move_out_of_done_column_unmarks(client):
    b = await _board(client)
    c = await _card(client, b["columns"][2]["id"], "Передумал")
    assert (await client.get(f"/cards/{c['id']}")).json()["done"] is True
    await client.post(f"/cards/{c['id']}/move",
                      json={"to_column_id": b["columns"][0]["id"], "to_index": 0})
    got = (await client.get(f"/cards/{c['id']}")).json()
    assert got["done"] is False and got["done_at"] is None


async def test_move_between_non_done_columns_keeps_flag(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Просто едет")
    await client.post(f"/cards/{c['id']}/move",
                      json={"to_column_id": b["columns"][1]["id"], "to_index": 0})
    assert (await client.get(f"/cards/{c['id']}")).json()["done"] is False


async def test_move_across_boards(client):
    b1 = await _board(client, name="Первая")
    b2 = await _board(client, name="Вторая")
    c = await _card(client, b1["columns"][0]["id"], "Уезжает на другую доску")
    r = await client.post(f"/cards/{c['id']}/move",
                          json={"to_column_id": b2["columns"][0]["id"], "to_index": 0})
    assert r.status_code == 200
    assert await _titles(client, b1, 0) == []
    assert await _titles(client, b2, 0) == ["Уезжает на другую доску"]


async def test_subtask_cannot_be_moved_to_column(client):
    b = await _board(client)
    parent = await _card(client, b["columns"][0]["id"], "Родитель")
    sub = (await client.post("/cards", json={"parent_card_id": parent["id"],
                                             "title": "Подзадача"})).json()
    r = await client.post(f"/cards/{sub['id']}/move",
                          json={"to_column_id": b["columns"][1]["id"], "to_index": 0})
    assert r.status_code == 400


async def test_move_to_unknown_column_is_400(client):
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "X")
    r = await client.post(f"/cards/{c['id']}/move", json={"to_column_id": MISSING, "to_index": 0})
    assert r.status_code == 400


async def test_done_moves_card_into_done_column(client):
    """«Сделано» переносит карточку, а не ставит вторую галочку рядом с
    положением на доске — источник правды один."""
    b = await _board(client)
    c = await _card(client, b["columns"][0]["id"], "Закрываю")
    assert (await client.post(f"/cards/{c['id']}/done")).status_code == 200
    assert await _titles(client, b, 0) == []
    assert await _titles(client, b, 2) == ["Закрываю"]
    assert (await client.get(f"/cards/{c['id']}")).json()["done"] is True


async def test_undone_returns_card_to_first_open_column(client):
    b = await _board(client)
    c = await _card(client, b["columns"][2]["id"], "Вернуть в работу")
    await client.post(f"/cards/{c['id']}/undone")
    assert await _titles(client, b, 0) == ["Вернуть в работу"]
    assert (await client.get(f"/cards/{c['id']}")).json()["done"] is False


async def test_done_without_done_column_just_sets_flag(client):
    """Доска без is_done-колонки — законный случай: тогда флаг ставится прямо."""
    b = await _board(client)
    await client.delete(f"/columns/{b['columns'][2]['id']}")
    c = await _card(client, b["columns"][0]["id"], "Некуда переносить")
    await client.post(f"/cards/{c['id']}/done")
    got = (await client.get(f"/cards/{c['id']}")).json()
    assert got["done"] is True and got["column_id"] == b["columns"][0]["id"]


async def test_done_on_subtask_sets_flag(client):
    b = await _board(client)
    parent = await _card(client, b["columns"][0]["id"], "Родитель")
    sub = (await client.post("/cards", json={"parent_card_id": parent["id"],
                                             "title": "Подзадача"})).json()
    await client.post(f"/cards/{sub['id']}/done")
    assert (await client.get(f"/cards/{sub['id']}")).json()["done"] is True


async def test_missing_card_is_404(client):
    assert (await client.get(f"/cards/{MISSING}")).status_code == 404
    assert (await client.patch(f"/cards/{MISSING}", json={"title": "X"})).status_code == 404
    assert (await client.delete(f"/cards/{MISSING}")).status_code == 404
