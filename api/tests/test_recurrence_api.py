from datetime import date

from app import daytime


async def _board(client, name: str = "Доска") -> dict:
    b = (await client.post("/boards", json={"name": name})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str = "Полить цветы", **body) -> dict:
    return (await client.post("/cards",
                              json={"column_id": column_id, "title": title, **body})).json()


async def _column_titles(client, board: dict, index: int) -> list[str]:
    cols = (await client.get(f"/boards/{board['id']}/full")).json()["columns"]
    return [c["title"] for c in cols[index]["cards"]]


async def test_closing_repeating_card_spawns_the_next_one(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily",
                       due_date=daytime.today().isoformat())
    await client.post(f"/cards/{card['id']}/move",
                      json={"to_column_id": b["columns"][2]["id"], "to_index": 0})
    assert await _column_titles(client, b, 0) == ["Полить цветы"]
    assert await _column_titles(client, b, 2) == ["Полить цветы"]


async def test_the_new_card_gets_the_next_due_date(client):
    b = await _board(client)
    today = daytime.today()
    card = await _card(client, b["columns"][0]["id"], repeat_rule="every:3d",
                       due_date=today.isoformat())
    await client.post(f"/cards/{card['id']}/done")
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    fresh = cols[0]["cards"][0]
    assert fresh["due_date"] == date.fromordinal(today.toordinal() + 3).isoformat()


async def test_the_new_card_is_not_done(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily")
    await client.post(f"/cards/{card['id']}/done")
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    assert cols[0]["cards"][0]["done"] is False


async def test_card_without_rule_does_not_spawn(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"])
    await client.post(f"/cards/{card['id']}/done")
    assert await _column_titles(client, b, 0) == []


async def test_repeat_until_in_the_past_stops_the_chain(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily",
                       repeat_until="2020-01-01")
    await client.post(f"/cards/{card['id']}/done")
    assert await _column_titles(client, b, 0) == []


async def test_garbage_rule_does_not_break_closing(client):
    """Опечатка в правиле не должна мешать закрыть карточку."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="каждый вторник")
    r = await client.post(f"/cards/{card['id']}/done")
    assert r.status_code == 200 and r.json()["done"] is True
    assert await _column_titles(client, b, 0) == []


async def test_description_labels_and_priority_are_copied(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily",
                       description="из лейки", priority="high")
    label = (await client.post("/labels", json={"name": "быт"})).json()
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    await client.post(f"/cards/{card['id']}/done")
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    fresh_brief = cols[0]["cards"][0]
    assert fresh_brief["priority"] == "high"
    assert [x["name"] for x in fresh_brief["labels"]] == ["быт"]
    fresh = (await client.get(f"/cards/{fresh_brief['id']}")).json()
    assert fresh["description"] == "из лейки"
    assert fresh["repeat_rule"] == "daily"


async def test_subtasks_are_copied_unchecked(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily")
    sub = (await client.post("/cards", json={"parent_card_id": card["id"],
                                             "title": "Проверить поддон"})).json()
    await client.post(f"/cards/{sub['id']}/done")
    await client.post(f"/cards/{card['id']}/done")
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    fresh = (await client.get(f"/cards/{cols[0]['cards'][0]['id']}")).json()
    assert [s["title"] for s in fresh["subtasks"]] == ["Проверить поддон"]
    assert fresh["subtasks"][0]["done"] is False, \
        "подзадачи нового повтора ещё не сделаны — это новое выполнение"


async def test_comments_and_history_are_not_copied(client):
    """Комментарии и журнал принадлежат конкретному выполнению, а не задаче
    вообще: тащить их в каждую копию значит хоронить новое в старом."""
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily")
    await client.post(f"/cards/{card['id']}/comments", json={"body": "полил"})
    await client.post(f"/cards/{card['id']}/done")
    cols = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    fresh_id = cols[0]["cards"][0]["id"]
    activity = (await client.get(f"/cards/{fresh_id}/activity")).json()
    assert activity["comments"] == []
    assert [e["kind"] for e in activity["events"]] == ["created"]


async def test_spawn_happens_once_per_closing(client):
    b = await _board(client)
    card = await _card(client, b["columns"][0]["id"], repeat_rule="daily")
    await client.post(f"/cards/{card['id']}/done")
    await client.post(f"/cards/{card['id']}/done")
    assert len(await _column_titles(client, b, 0)) == 1


async def test_moving_back_out_of_done_does_not_spawn(client):
    b = await _board(client)
    card = await _card(client, b["columns"][2]["id"], repeat_rule="daily")
    await client.post(f"/cards/{card['id']}/move",
                      json={"to_column_id": b["columns"][0]["id"], "to_index": 0})
    assert len(await _column_titles(client, b, 0)) == 1


async def test_subtask_with_a_rule_does_not_spawn_a_card(client):
    """У подзадачи повтора быть не должно: она живёт внутри карточки, и
    порождать из неё верхнеуровневую задачу в колонке родителя — бессмыслица.
    Форма правило подзадаче не даёт, но API обязан устоять и без формы."""
    b = await _board(client)
    parent = await _card(client, b["columns"][0]["id"], "Родитель")
    sub = (await client.post("/cards", json={"parent_card_id": parent["id"],
                                             "title": "Подзадача",
                                             "repeat_rule": "daily"})).json()
    await client.post(f"/cards/{sub['id']}/done")
    assert await _column_titles(client, b, 0) == ["Родитель"]
