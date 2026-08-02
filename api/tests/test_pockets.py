from sqlalchemy import select

from app.models import Account, Transaction


async def _c24(session) -> str:
    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.commit()
    return str(a.id)


async def test_create_list_patch(client, session) -> None:
    c24 = await _c24(session)
    r = await client.post("/pockets", json={"name": "Apple", "parent_account_id": c24, "target_minor": 120000})
    assert r.status_code == 201
    pid = r.json()["id"]
    lst = (await client.get("/pockets")).json()
    assert lst[0]["name"] == "Apple" and lst[0]["balance_minor"] == 0 and lst[0]["target_minor"] == 120000
    r = await client.patch(f"/pockets/{pid}", json={"target_minor": 150000})
    assert r.json()["target_minor"] == 150000


async def test_create_validation(client, session) -> None:
    c24 = await _c24(session)
    assert (await client.post("/pockets", json={"name": "__unattributed__", "parent_account_id": c24})).status_code == 400
    p = (await client.post("/pockets", json={"name": "Sparen", "parent_account_id": c24})).json()
    assert (await client.post("/pockets", json={"name": "x", "parent_account_id": p["id"]})).status_code == 400  # родитель — копилка


async def test_unattributed_name_stripped(client, session) -> None:
    c24 = await _c24(session)
    # имя, совпадающее с __unattributed__ после strip, guard не обходит
    r = await client.post("/pockets", json={"name": " __unattributed__", "parent_account_id": c24})
    assert r.status_code == 400
    pid = (await client.post("/pockets", json={"name": "Sparen", "parent_account_id": c24})).json()["id"]
    r = await client.patch(f"/pockets/{pid}", json={"name": "  __unattributed__ "})
    assert r.status_code == 400


async def test_adjust_creates_one_sided_transfer(client, session) -> None:
    c24 = await _c24(session)
    pid = (await client.post("/pockets", json={"name": "Sparen", "parent_account_id": c24})).json()["id"]
    r = await client.post(f"/pockets/{pid}/adjust", json={"actual_balance_minor": 80000})
    assert r.status_code == 200
    lst = (await client.get("/pockets")).json()
    assert next(p for p in lst if p["id"] == pid)["balance_minor"] == 80000
    tx = (await session.scalars(select(Transaction))).all()
    assert len(tx) == 1 and tx[0].kind == "transfer" and tx[0].matched_transaction_id is None
    # повторный adjust на то же значение — операций не добавляет
    await client.post(f"/pockets/{pid}/adjust", json={"actual_balance_minor": 80000})
    assert len((await session.scalars(select(Transaction))).all()) == 1
