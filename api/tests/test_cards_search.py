from app.models import Goal


async def _board(client, name: str, goal_id: str | None = None) -> dict:
    b = (await client.post("/boards", json={"name": name, "goal_id": goal_id})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _card(client, column_id: str, title: str, **body) -> dict:
    return (await client.post("/cards",
                              json={"column_id": column_id, "title": title, **body})).json()


async def _titles(client, query: str = "") -> list[str]:
    r = await client.get(f"/cards{query}")
    assert r.status_code == 200, r.text
    return [c["title"] for c in r.json()]


async def test_lists_all_cards_across_boards(client):
    a = await _board(client, "Первая")
    b = await _board(client, "Вторая")
    await _card(client, a["columns"][0]["id"], "Из первой")
    await _card(client, b["columns"][0]["id"], "Из второй")
    assert sorted(await _titles(client)) == ["Из второй", "Из первой"]


async def test_search_is_case_insensitive_substring(client):
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "Позвонить в Банк")
    await _card(client, b["columns"][0]["id"], "Купить хлеб")
    assert await _titles(client, "?q=банк") == ["Позвонить в Банк"]


async def test_search_looks_into_description(client):
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "Без ключа", description="внутри лежит пароль")
    assert await _titles(client, "?q=пароль") == ["Без ключа"]


async def test_filter_by_board(client):
    a = await _board(client, "Первая")
    b = await _board(client, "Вторая")
    await _card(client, a["columns"][0]["id"], "Тут")
    await _card(client, b["columns"][0]["id"], "Не тут")
    assert await _titles(client, f"?board_id={a['id']}") == ["Тут"]


async def test_filter_by_goal(client, session):
    g = Goal(title="Полумарафон", year_vision="21 км")
    session.add(g)
    await session.commit()
    with_goal = await _board(client, "Тренировки", str(g.id))
    without = await _board(client, "Быт")
    await _card(client, with_goal["columns"][0]["id"], "Длинная пробежка")
    await _card(client, without["columns"][0]["id"], "Помыть посуду")
    assert await _titles(client, f"?goal_id={g.id}") == ["Длинная пробежка"]


async def test_filter_by_label(client):
    b = await _board(client, "Доска")
    card = await _card(client, b["columns"][0]["id"], "С меткой")
    await _card(client, b["columns"][0]["id"], "Без метки")
    label = (await client.post("/labels", json={"name": "срочно"})).json()
    await client.post(f"/cards/{card['id']}/labels/{label['id']}")
    assert await _titles(client, f"?label_id={label['id']}") == ["С меткой"]


async def test_filter_by_done(client):
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "В работе")
    await _card(client, b["columns"][2]["id"], "Закрыта")
    assert await _titles(client, "?done=true") == ["Закрыта"]
    assert await _titles(client, "?done=false") == ["В работе"]


async def test_filter_by_priority(client):
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "Горит", priority="high")
    await _card(client, b["columns"][0]["id"], "Подождёт")
    assert await _titles(client, "?priority=high") == ["Горит"]


async def test_filter_by_due_before(client):
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "Скоро", due_date="2026-09-01")
    await _card(client, b["columns"][0]["id"], "Потом", due_date="2026-12-01")
    await _card(client, b["columns"][0]["id"], "Без срока")
    assert await _titles(client, "?due_before=2026-10-01") == ["Скоро"]


async def test_archived_hidden_by_default(client):
    b = await _board(client, "Доска")
    card = await _card(client, b["columns"][0]["id"], "В архиве")
    await client.patch(f"/cards/{card['id']}", json={"archived": True})
    assert await _titles(client) == []
    assert await _titles(client, "?archived=true") == ["В архиве"]


async def test_subtasks_are_not_in_the_flat_list(client):
    """Плоский список — это задачи, а не их внутренние пункты: иначе «Все
    задачи» превращается в кашу из карточек и их же подзадач."""
    b = await _board(client, "Доска")
    parent = await _card(client, b["columns"][0]["id"], "Родитель")
    await client.post("/cards", json={"parent_card_id": parent["id"], "title": "Подзадача"})
    assert await _titles(client) == ["Родитель"]


async def test_result_carries_board_and_goal(client, session):
    g = Goal(title="Полумарафон", year_vision="21 км")
    session.add(g)
    await session.commit()
    b = await _board(client, "Тренировки", str(g.id))
    await _card(client, b["columns"][0]["id"], "Пробежка")
    got = (await client.get("/cards")).json()[0]
    assert got["board_name"] == "Тренировки" and got["goal_title"] == "Полумарафон"
    assert got["column_name"] == "Надо"


async def test_combined_filters(client):
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "Срочный отчёт", priority="high",
                due_date="2026-09-01")
    await _card(client, b["columns"][0]["id"], "Срочный звонок", priority="high",
                due_date="2026-12-01")
    assert await _titles(client, "?q=срочный&priority=high&due_before=2026-10-01") \
        == ["Срочный отчёт"]


async def test_empty_result_is_ok(client):
    assert await _titles(client, "?q=такого-нет") == []


async def test_sorted_by_due_date_then_title(client):
    """Плоский список читают сверху вниз — ближайший срок должен быть первым,
    а карточки без срока не должны вклиниваться в середину."""
    b = await _board(client, "Доска")
    await _card(client, b["columns"][0]["id"], "Без срока")
    await _card(client, b["columns"][0]["id"], "Позже", due_date="2026-12-01")
    await _card(client, b["columns"][0]["id"], "Раньше", due_date="2026-09-01")
    assert await _titles(client) == ["Раньше", "Позже", "Без срока"]
