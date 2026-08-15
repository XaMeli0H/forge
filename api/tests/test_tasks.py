from datetime import date, timedelta


async def test_create_and_list(client) -> None:
    r = await client.post("/tasks", json={"title": "Позвонить в банк"})
    assert r.status_code == 201
    t = r.json()
    assert t["title"] == "Позвонить в банк" and t["done"] is False
    assert t["done_at"] is None and t["overdue"] is False
    assert [x["title"] for x in (await client.get("/tasks")).json()] == ["Позвонить в банк"]


async def test_toggle_done_sets_and_clears_done_at(client) -> None:
    tid = (await client.post("/tasks", json={"title": "Задача"})).json()["id"]
    t = (await client.patch(f"/tasks/{tid}", json={"done": True})).json()
    assert t["done"] is True and t["done_at"] is not None
    t = (await client.patch(f"/tasks/{tid}", json={"done": False})).json()
    assert t["done"] is False and t["done_at"] is None


async def test_overdue_flag(client) -> None:
    past = (date.today() - timedelta(days=1)).isoformat()
    tid = (await client.post("/tasks", json={"title": "Просроченная", "due_date": past})).json()["id"]
    assert (await client.get("/tasks")).json()[0]["overdue"] is True
    # выполненная задача перестаёт быть просроченной
    assert (await client.patch(f"/tasks/{tid}", json={"done": True})).json()["overdue"] is False


async def test_due_today_is_not_overdue(client) -> None:
    await client.post("/tasks", json={"title": "Сегодня", "due_date": date.today().isoformat()})
    assert (await client.get("/tasks")).json()[0]["overdue"] is False


async def test_open_tasks_come_before_done(client) -> None:
    a = (await client.post("/tasks", json={"title": "A"})).json()["id"]
    await client.post("/tasks", json={"title": "B"})
    await client.patch(f"/tasks/{a}", json={"done": True})
    assert [t["title"] for t in (await client.get("/tasks")).json()] == ["B", "A"]


async def test_patch_fields_and_delete(client) -> None:
    tid = (await client.post("/tasks", json={"title": "Черновик"})).json()["id"]
    t = (await client.patch(f"/tasks/{tid}", json={"title": "Готово", "note": "детали"})).json()
    assert t["title"] == "Готово" and t["note"] == "детали"
    assert (await client.delete(f"/tasks/{tid}")).status_code == 204
    assert (await client.get("/tasks")).json() == []


async def test_validation(client) -> None:
    assert (await client.post("/tasks", json={"title": "   "})).status_code == 400
    bad = "00000000-0000-0000-0000-000000000000"
    assert (await client.patch(f"/tasks/{bad}", json={"done": True})).status_code == 404
    assert (await client.delete(f"/tasks/{bad}")).status_code == 404
