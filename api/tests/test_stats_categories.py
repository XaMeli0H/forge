from datetime import datetime, timezone

from app.models import Account, Category, Transaction


async def _acc(session) -> Account:
    a = Account(name="C24", currency="EUR", kind="bank")
    session.add(a)
    await session.commit()
    return a


async def _cat(session, name: str, icon: str = "🛒") -> Category:
    c = Category(name=name, icon=icon, c24_names=[])
    session.add(c)
    await session.commit()
    return c


async def _tx(session, acc, amount, day="2026-08-10", cat=None, kind="regular") -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=datetime.fromisoformat(f"{day}T12:00:00+00:00"),
        merchant="x", source="manual", kind=kind,
        category_id=cat.id if cat else None)
    session.add(t)
    await session.commit()
    return t


def _by_name(body) -> dict:
    return {i["name"]: i for i in body["items"]}


async def test_groups_spending_by_category(client, session) -> None:
    acc = await _acc(session)
    food = await _cat(session, "Продукты")
    fun = await _cat(session, "Развлечения", "🎉")
    await _tx(session, acc, -1200, cat=food)
    await _tx(session, acc, -800, day="2026-08-20", cat=food)
    await _tx(session, acc, -4500, cat=fun)

    r = await client.get("/stats/categories?month=2026-08")

    assert r.status_code == 200
    items = _by_name(r.json())
    assert items["Продукты"]["spent_base_minor"] == -2000
    assert items["Продукты"]["icon"] == "🛒"
    assert items["Развлечения"]["spent_base_minor"] == -4500


async def test_previous_month_comes_alongside(client, session) -> None:
    acc = await _acc(session)
    food = await _cat(session, "Продукты")
    await _tx(session, acc, -2000, cat=food)
    await _tx(session, acc, -3000, day="2026-07-15", cat=food)

    items = _by_name((await client.get("/stats/categories?month=2026-08")).json())
    assert items["Продукты"]["spent_base_minor"] == -2000
    assert items["Продукты"]["prev_spent_base_minor"] == -3000


async def test_category_only_in_previous_month_still_shown(client, session) -> None:
    """Иначе не видно, что категория пропала — а это и есть интересная новость."""
    acc = await _acc(session)
    fun = await _cat(session, "Развлечения")
    await _tx(session, acc, -5000, day="2026-07-15", cat=fun)

    items = _by_name((await client.get("/stats/categories?month=2026-08")).json())
    assert items["Развлечения"]["spent_base_minor"] == 0
    assert items["Развлечения"]["prev_spent_base_minor"] == -5000


async def test_uncategorized_is_its_own_row(client, session) -> None:
    acc = await _acc(session)
    await _tx(session, acc, -700)

    body = (await client.get("/stats/categories?month=2026-08")).json()
    row = next(i for i in body["items"] if i["category_id"] is None)
    assert row["spent_base_minor"] == -700 and row["name"] is None


async def test_transfers_and_debts_are_not_spending(client, session) -> None:
    acc = await _acc(session)
    food = await _cat(session, "Продукты")
    await _tx(session, acc, -1000, cat=food)
    await _tx(session, acc, -30000, cat=food, kind="transfer")
    await _tx(session, acc, -15000, cat=food, kind="debt")

    items = _by_name((await client.get("/stats/categories?month=2026-08")).json())
    assert items["Продукты"]["spent_base_minor"] == -1000


async def test_income_does_not_count_as_negative_spending(client, session) -> None:
    acc = await _acc(session)
    salary = await _cat(session, "Зарплата", "💰")
    await _tx(session, acc, 188344, cat=salary)

    body = (await client.get("/stats/categories?month=2026-08")).json()
    assert all(i["name"] != "Зарплата" for i in body["items"])


async def test_compensation_reduces_its_category(client, session) -> None:
    acc = await _acc(session)
    fun = await _cat(session, "Развлечения")
    await _tx(session, acc, -9300, cat=fun)
    await _tx(session, acc, 4000, cat=fun, kind="compensation")

    items = _by_name((await client.get("/stats/categories?month=2026-08")).json())
    assert items["Развлечения"]["spent_base_minor"] == -5300


async def test_month_boundaries_are_exact(client, session) -> None:
    acc = await _acc(session)
    food = await _cat(session, "Продукты")
    await _tx(session, acc, -100, day="2026-08-01", cat=food)
    await _tx(session, acc, -200, day="2026-08-31", cat=food)
    await _tx(session, acc, -400, day="2026-09-01", cat=food)

    items = _by_name((await client.get("/stats/categories?month=2026-08")).json())
    assert items["Продукты"]["spent_base_minor"] == -300


async def test_january_looks_back_into_december(client, session) -> None:
    acc = await _acc(session)
    food = await _cat(session, "Продукты")
    await _tx(session, acc, -900, day="2025-12-10", cat=food)

    items = _by_name((await client.get("/stats/categories?month=2026-01")).json())
    assert items["Продукты"]["prev_spent_base_minor"] == -900


async def test_bad_month_rejected(client, session) -> None:
    for bad in ["2026-13", "26-08", "август", "2026-08-01"]:
        assert (await client.get(f"/stats/categories?month={bad}")).status_code == 422


async def test_empty_month_is_empty_list(client, session) -> None:
    r = await client.get("/stats/categories?month=2026-08")
    assert r.status_code == 200 and r.json() == {"month": "2026-08", "items": []}
