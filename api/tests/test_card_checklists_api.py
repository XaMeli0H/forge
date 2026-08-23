"""Именованные чек-листы карточки и превращение пункта в задачу."""
MISSING = "00000000-0000-0000-0000-000000000009"


async def _board(client, name: str = "Доска") -> dict:
    b = (await client.post("/boards", json={"name": name})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str = "Карточка") -> dict:
    return (await client.post("/cards",
                              json={"column_id": column_id, "title": title})).json()


async def _checklist(client, card_id: str, name: str = "SMART") -> dict:
    r = await client.post(f"/cards/{card_id}/checklists", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def _item(client, checklist_id: str, text: str) -> dict:
    r = await client.post(f"/checklists/{checklist_id}/items", json={"text": text})
    assert r.status_code == 201, r.text
    return r.json()


async def _card_state(client, card_id: str) -> dict:
    return (await client.get(f"/cards/{card_id}")).json()


# --- чек-листы ---

async def test_create_checklist_with_items(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    await _item(client, cl["id"], "S — конкретная")
    await _item(client, cl["id"], "M — измеримая")

    lists = (await _card_state(client, card["id"]))["checklists"]
    assert len(lists) == 1 and lists[0]["name"] == "SMART"
    assert [i["text"] for i in lists[0]["items"]] == ["S — конкретная", "M — измеримая"]
    assert lists[0]["done"] == 0 and lists[0]["total"] == 2


async def test_several_checklists_keep_their_order(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await _checklist(client, card["id"], "SMART")
    await _checklist(client, card["id"], "Цели")
    names = [c["name"] for c in (await _card_state(client, card["id"]))["checklists"]]
    assert names == ["SMART", "Цели"]


async def test_checklist_percent_counts_only_its_own_items(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    first = await _checklist(client, card["id"], "SMART")
    second = await _checklist(client, card["id"], "Цели")
    a = await _item(client, first["id"], "раз")
    await _item(client, second["id"], "два")
    await client.patch(f"/items/{a['id']}", json={"done": True})

    lists = (await _card_state(client, card["id"]))["checklists"]
    assert (lists[0]["done"], lists[0]["total"]) == (1, 1)
    assert (lists[1]["done"], lists[1]["total"]) == (0, 1)


async def test_rename_and_delete_checklist(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    await _item(client, cl["id"], "пункт")
    r = await client.patch(f"/checklists/{cl['id']}", json={"name": "Проработка"})
    assert r.status_code == 200
    assert (await _card_state(client, card["id"]))["checklists"][0]["name"] == "Проработка"
    assert (await client.delete(f"/checklists/{cl['id']}")).status_code == 204
    assert (await _card_state(client, card["id"]))["checklists"] == []


async def test_blank_names_and_texts_rejected(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    assert (await client.post(f"/cards/{card['id']}/checklists",
                              json={"name": "  "})).status_code == 400
    cl = await _checklist(client, card["id"])
    assert (await client.post(f"/checklists/{cl['id']}/items",
                              json={"text": "   "})).status_code == 400


async def test_item_text_and_order_are_editable(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    first = await _item(client, cl["id"], "первый")
    await _item(client, cl["id"], "второй")
    await client.patch(f"/items/{first['id']}", json={"text": "правленый", "sort_order": 5})
    items = (await _card_state(client, card["id"]))["checklists"][0]["items"]
    assert [i["text"] for i in items] == ["второй", "правленый"]


async def test_delete_item(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "пункт")
    assert (await client.delete(f"/items/{item['id']}")).status_code == 204
    assert (await _card_state(client, card["id"]))["checklists"][0]["items"] == []


async def test_counters_on_the_board_sum_all_checklists(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    first = await _checklist(client, card["id"], "SMART")
    second = await _checklist(client, card["id"], "Цели")
    a = await _item(client, first["id"], "раз")
    await _item(client, second["id"], "два")
    await client.patch(f"/items/{a['id']}", json={"done": True})

    brief = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]["cards"][0]
    assert brief["checklist_done"] == 1 and brief["checklist_total"] == 2


async def test_missing_ids_are_404(client):
    assert (await client.post(f"/cards/{MISSING}/checklists",
                              json={"name": "X"})).status_code == 404
    assert (await client.post(f"/checklists/{MISSING}/items",
                              json={"text": "X"})).status_code == 404
    assert (await client.patch(f"/items/{MISSING}", json={"done": True})).status_code == 404


# --- пункт превращается в карточку ---

async def test_item_becomes_a_card(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], "Полумарафон")
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Найти тренера")

    r = await client.post(f"/items/{item['id']}/card")
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["title"] == "Найти тренера"

    fresh = (await _card_state(client, card["id"]))["checklists"][0]["items"][0]
    assert fresh["generated_card_id"] == made["id"]


async def test_generated_card_lands_in_the_first_working_column(client):
    b = await _board(client)
    card = await _card(client, b["columns"][1]["id"], "В работе")
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    made = (await client.post(f"/items/{item['id']}/card")).json()
    assert made["column_id"] == b["columns"][0]["id"]


async def test_second_conversion_rejected(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    await client.post(f"/items/{item['id']}/card")
    r = await client.post(f"/items/{item['id']}/card")
    assert r.status_code == 400 and "уже" in r.json()["detail"]


async def test_closing_the_card_marks_the_item(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    made = (await client.post(f"/items/{item['id']}/card")).json()

    await client.post(f"/cards/{made['id']}/done")
    fresh = (await _card_state(client, card["id"]))["checklists"][0]["items"][0]
    assert fresh["done"] is True


async def test_reopening_the_card_clears_the_item(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    made = (await client.post(f"/items/{item['id']}/card")).json()
    await client.post(f"/cards/{made['id']}/done")
    await client.post(f"/cards/{made['id']}/undone")
    fresh = (await _card_state(client, card["id"]))["checklists"][0]["items"][0]
    assert fresh["done"] is False


async def test_checking_the_item_closes_the_card(client):
    """Связь двусторонняя: отметил пункт — задача уехала в «Готово»."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    made = (await client.post(f"/items/{item['id']}/card")).json()

    await client.patch(f"/items/{item['id']}", json={"done": True})
    assert (await _card_state(client, made["id"]))["done"] is True


async def test_unchecking_the_item_returns_the_card_to_work(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    made = (await client.post(f"/items/{item['id']}/card")).json()
    await client.patch(f"/items/{item['id']}", json={"done": True})
    await client.patch(f"/items/{item['id']}", json={"done": False})
    assert (await _card_state(client, made["id"]))["done"] is False


async def test_deleting_the_card_keeps_the_item(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Задача")
    made = (await client.post(f"/items/{item['id']}/card")).json()
    await client.delete(f"/cards/{made['id']}")
    fresh = (await _card_state(client, card["id"]))["checklists"][0]["items"][0]
    assert fresh["text"] == "Задача" and fresh["generated_card_id"] is None


async def test_plain_item_toggle_touches_no_card(client):
    """У пункта без сгенерированной задачи отметка — просто отметка."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    cl = await _checklist(client, card["id"])
    item = await _item(client, cl["id"], "Просто пункт")
    r = await client.patch(f"/items/{item['id']}", json={"done": True})
    assert r.status_code == 200
    assert (await _card_state(client, card["id"]))["checklists"][0]["items"][0]["done"] is True
