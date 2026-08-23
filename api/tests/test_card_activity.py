MISSING = "00000000-0000-0000-0000-000000000009"


async def _board(client, name: str = "Доска") -> dict:
    b = (await client.post("/boards", json={"name": name})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str = "Карточка", **body) -> dict:
    return (await client.post("/cards",
                              json={"column_id": column_id, "title": title, **body})).json()


async def _activity(client, card_id: str) -> dict:
    r = await client.get(f"/cards/{card_id}/activity")
    assert r.status_code == 200, r.text
    return r.json()


async def _kinds(client, card_id: str) -> list[str]:
    return [e["kind"] for e in (await _activity(client, card_id))["events"]]


# --- комментарии ---

async def test_add_and_list_comments(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    r = await client.post(f"/cards/{card['id']}/comments", json={"body": "первый"})
    assert r.status_code == 201
    await client.post(f"/cards/{card['id']}/comments", json={"body": "второй"})
    bodies = [c["body"] for c in (await _activity(client, card["id"]))["comments"]]
    assert bodies == ["первый", "второй"], "комментарии читают сверху вниз, от старых к новым"


async def test_blank_comment_rejected(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    assert (await client.post(f"/cards/{card['id']}/comments",
                              json={"body": "   "})).status_code == 400


async def test_edit_and_delete_comment(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    c = (await client.post(f"/cards/{card['id']}/comments", json={"body": "черновик"})).json()
    assert (await client.patch(f"/comments/{c['id']}",
                               json={"body": "правка"})).json()["body"] == "правка"
    assert (await client.delete(f"/comments/{c['id']}")).status_code == 204
    assert (await _activity(client, card["id"]))["comments"] == []


async def test_comment_count_lands_on_board(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.post(f"/cards/{card['id']}/comments", json={"body": "есть"})
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    assert cols[0]["cards"][0]["comment_count"] == 1


async def test_deleting_card_removes_comments(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.post(f"/cards/{card['id']}/comments", json={"body": "исчезнет"})
    await client.delete(f"/cards/{card['id']}")
    assert (await client.get(f"/cards/{card['id']}/activity")).status_code == 404


async def test_missing_comment_is_404(client):
    assert (await client.patch(f"/comments/{MISSING}", json={"body": "x"})).status_code == 404
    assert (await client.delete(f"/comments/{MISSING}")).status_code == 404


# --- журнал ---

async def test_creation_is_logged(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    events = (await _activity(client, card["id"]))["events"]
    assert [e["kind"] for e in events] == ["created"]
    assert events[0]["payload"]["column"] == "Надо"


async def test_move_logs_both_column_names(client):
    """В журнале должно быть видно «откуда → куда», а не просто «переместили»:
    иначе история переносов бесполезна."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.post(f"/cards/{card['id']}/move",
                      json={"to_column_id": b["columns"][1]["id"], "to_index": 0})
    moved = [e for e in (await _activity(client, card["id"]))["events"] if e["kind"] == "moved"]
    assert moved[0]["payload"] == {"from": "Надо", "to": "В работе"}


async def test_move_within_column_is_not_logged(client):
    """Перестановка внутри колонки — не событие: иначе журнал забьётся шумом
    от каждого подтягивания карточки вверх."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await _card(client, b["columns"][0]["id"], "Соседка")
    await client.post(f"/cards/{card['id']}/move",
                      json={"to_column_id": b["columns"][0]["id"], "to_index": 1})
    assert await _kinds(client, card["id"]) == ["created"]


async def test_done_and_undone_are_logged(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.post(f"/cards/{card['id']}/done")
    await client.post(f"/cards/{card['id']}/undone")
    kinds = await _kinds(client, card["id"])
    assert "done" in kinds and "undone" in kinds


async def test_rename_logs_old_and_new(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], "Старое имя")
    await client.patch(f"/cards/{card['id']}", json={"title": "Новое имя"})
    renamed = [e for e in (await _activity(client, card["id"]))["events"]
               if e["kind"] == "renamed"]
    assert renamed[0]["payload"] == {"from": "Старое имя", "to": "Новое имя"}


async def test_due_date_change_is_logged(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], due_date="2026-09-01")
    await client.patch(f"/cards/{card['id']}", json={"due_date": "2026-10-01"})
    changed = [e for e in (await _activity(client, card["id"]))["events"]
               if e["kind"] == "due_changed"]
    assert changed[0]["payload"] == {"from": "2026-09-01", "to": "2026-10-01"}


async def test_patch_without_changes_logs_nothing(client):
    """Сохранение формы без единой правки не должно оставлять след — иначе
    журнал перестаёт что-либо значить."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], "Имя")
    await client.patch(f"/cards/{card['id']}", json={"title": "Имя", "description": ""})
    assert await _kinds(client, card["id"]) == ["created"]


async def test_labels_are_logged_by_name(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    label = (await client.post("/labels", json={"name": "срочно"})).json()
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    await client.delete(f"/cards/{card['id']}/labels/{label['id']}")
    events = (await _activity(client, card["id"]))["events"]
    added = [e for e in events if e["kind"] == "label_added"]
    removed = [e for e in events if e["kind"] == "label_removed"]
    assert added[0]["payload"] == {"label": "срочно"}
    assert removed[0]["payload"] == {"label": "срочно"}


async def test_archiving_is_logged(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.patch(f"/cards/{card['id']}", json={"archived": True})
    assert "archived" in await _kinds(client, card["id"])


async def test_comment_is_logged(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.post(f"/cards/{card['id']}/comments", json={"body": "мысль"})
    assert "comment_added" in await _kinds(client, card["id"])


async def test_events_are_newest_first(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.patch(f"/cards/{card['id']}", json={"title": "Другое"})
    assert (await _kinds(client, card["id"]))[-1] == "created"
