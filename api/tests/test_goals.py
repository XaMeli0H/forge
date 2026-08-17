from datetime import date, datetime, timedelta, timezone

from app.models import Account, Transaction


async def _pocket(session, balance_minor: int) -> str:
    bank = Account(name="C24", currency="EUR")
    session.add(bank)
    await session.flush()
    p = Account(name="Sparen", currency="EUR", kind="pocket", parent_account_id=bank.id)
    session.add(p)
    await session.flush()
    session.add(Transaction(
        account_id=p.id, amount_minor=balance_minor, currency="EUR",
        amount_base_minor=balance_minor, occurred_at=datetime.now(timezone.utc),
        source="manual", kind="transfer"))
    await session.commit()
    return str(p.id)


async def test_create_and_list(client) -> None:
    r = await client.post("/goals", json={
        "title": "Машина", "year_vision": "новая машина без кредита", "target_minor": 1000000})
    assert r.status_code == 201
    g = r.json()
    assert g["title"] == "Машина" and g["currency"] == "EUR" and g["status"] == "active"
    assert g["saved_minor"] == 0 and g["pct"] == 0 and g["remaining_minor"] == 1000000
    assert g["days_left"] is None
    lst = (await client.get("/goals")).json()
    assert [x["title"] for x in lst] == ["Машина"]


async def test_manual_progress_is_computed(client) -> None:
    gid = (await client.post("/goals", json={
        "title": "Ноут", "year_vision": "рабочий ноутбук",
        "target_minor": 200000, "saved_minor": 50000})).json()["id"]
    g = next(x for x in (await client.get("/goals")).json() if x["id"] == gid)
    assert g["saved_minor"] == 50000 and g["pct"] == 25 and g["remaining_minor"] == 150000


async def test_pocket_backed_goal_uses_pocket_balance(client, session) -> None:
    pid = await _pocket(session, 30000)
    # saved_minor задан руками, но привязка к копилке должна его перебить
    g = (await client.post("/goals", json={
        "title": "Отпуск", "year_vision": "две недели у моря",
        "target_minor": 120000, "pocket_id": pid, "saved_minor": 99999})).json()
    assert g["saved_minor"] == 30000 and g["pct"] == 25 and g["remaining_minor"] == 90000
    assert g["pocket_name"] == "Sparen"


async def test_days_left_reflects_due_date(client) -> None:
    due = date.today() + timedelta(days=10)
    g = (await client.post("/goals", json={
        "title": "Взнос", "year_vision": "закрыть взнос вовремя",
        "target_minor": 5000, "due_date": due.isoformat()})).json()
    assert g["days_left"] == 10


async def test_patch_and_done_and_delete(client) -> None:
    gid = (await client.post("/goals", json={
        "title": "Цель", "year_vision": "видение цели", "target_minor": 1000})).json()["id"]
    r = await client.patch(f"/goals/{gid}", json={"title": "Цель 2", "saved_minor": 400})
    assert r.status_code == 200 and r.json()["title"] == "Цель 2" and r.json()["pct"] == 40
    r = await client.post(f"/goals/{gid}/done")
    assert r.status_code == 200 and r.json()["status"] == "done"
    assert (await client.delete(f"/goals/{gid}")).status_code == 204
    assert (await client.get("/goals")).json() == []


async def test_validation(client) -> None:
    assert (await client.post("/goals", json={
        "title": "x", "year_vision": "v", "target_minor": 0})).status_code == 422
    assert (await client.post("/goals", json={
        "title": "  ", "year_vision": "v", "target_minor": 100})).status_code == 400
    assert (await client.post("/goals", json={
        "title": "x", "year_vision": "   ", "target_minor": 100})).status_code == 400
    bad = "00000000-0000-0000-0000-000000000000"
    assert (await client.post("/goals", json={
        "title": "x", "year_vision": "v", "target_minor": 100, "pocket_id": bad})).status_code == 400
    assert (await client.patch(f"/goals/{bad}", json={"title": "x"})).status_code == 404
    assert (await client.delete(f"/goals/{bad}")).status_code == 404


async def test_active_goals_come_before_done(client) -> None:
    a = (await client.post("/goals", json={
        "title": "A", "year_vision": "видение A", "target_minor": 100})).json()["id"]
    (await client.post("/goals", json={"title": "B", "year_vision": "видение B", "target_minor": 100}))
    await client.post(f"/goals/{a}/done")
    assert [g["title"] for g in (await client.get("/goals")).json()] == ["B", "A"]
