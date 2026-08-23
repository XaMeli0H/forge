MISSING = "00000000-0000-0000-0000-000000000009"


async def _card_on_board(client) -> tuple[dict, dict]:
    b = (await client.post("/boards", json={"name": "Доска"})).json()
    col = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]
    c = (await client.post("/cards", json={"column_id": col["id"], "title": "Карточка"})).json()
    return b, c


async def _label(client, name: str = "срочно", color: str = "#e11") -> dict:
    r = await client.post("/labels", json={"name": name, "color": color})
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_and_list_labels(client):
    await _label(client, "срочно")
    await _label(client, "дом")
    assert [x["name"] for x in (await client.get("/labels")).json()] == ["срочно", "дом"]


async def test_blank_label_name_rejected(client):
    assert (await client.post("/labels", json={"name": "  "})).status_code == 400


async def test_rename_and_delete_label(client):
    label = await _label(client)
    assert (await client.patch(f"/labels/{label['id']}",
                               json={"name": "важно"})).json()["name"] == "важно"
    assert (await client.delete(f"/labels/{label['id']}")).status_code == 204
    assert (await client.get("/labels")).json() == []


async def test_attach_label_to_card(client):
    _, card = await _card_on_board(client)
    label = await _label(client)
    r = await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    assert r.status_code == 200
    assert [x["name"] for x in r.json()["labels"]] == ["срочно"]


async def test_attach_twice_is_idempotent(client):
    """Повторный тап по метке не должен падать: на телефоне это обычное дело."""
    _, card = await _card_on_board(client)
    label = await _label(client)
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    r = await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    assert r.status_code == 200 and len(r.json()["labels"]) == 1


async def test_detach_label(client):
    _, card = await _card_on_board(client)
    label = await _label(client)
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    r = await client.delete(f"/cards/{card['id']}/labels/{label['id']}")
    assert r.status_code == 200 and r.json()["labels"] == []


async def test_deleting_label_removes_it_from_cards(client):
    board, card = await _card_on_board(client)
    label = await _label(client)
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    await client.delete(f"/labels/{label['id']}")
    assert (await client.get(f"/cards/{card['id']}")).json()["labels"] == []


async def test_label_shows_up_on_board(client):
    board, card = await _card_on_board(client)
    label = await _label(client)
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    cols = (await client.get(f"/boards/{board['id']}/full")).json()["columns"]
    assert [x["name"] for x in cols[0]["cards"][0]["labels"]] == ["срочно"]


async def test_unknown_label_or_card_is_404(client):
    _, card = await _card_on_board(client)
    assert (await client.post(f"/cards/{card['id']}/labels/{MISSING}")).status_code == 404
    label = await _label(client)
    assert (await client.post(f"/cards/{MISSING}/labels/{label['id']}")).status_code == 404
    assert (await client.patch(f"/labels/{MISSING}", json={"name": "X"})).status_code == 404
