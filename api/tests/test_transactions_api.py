import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app import fx
from app.models import Account, Category


@pytest.fixture(autouse=True)
def _fx_cache_clean():
    """Фейковые курсы не должны переживать тест и течь в другие файлы."""
    fx._cache.clear()
    yield
    fx._cache.clear()


async def _acc(session, currency="EUR") -> str:
    a = Account(name=f"t-{currency}", currency=currency)
    session.add(a)
    await session.commit()
    return str(a.id)


def _rate(value: str):
    async def fake(d: date) -> Decimal:
        return Decimal(value)
    return fake


async def test_manual_eur_crud(client, session) -> None:
    acc = await _acc(session)
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -3490,
        "occurred_at": "2026-07-29T12:00:00Z", "merchant": "REWE",
    })
    assert r.status_code == 201
    tx = r.json()
    assert tx["amount_base_minor"] == -3490 and tx["currency"] == "EUR"

    r = await client.patch(f"/transactions/{tx['id']}", json={"amount_minor": -4000})
    assert r.json()["amount_base_minor"] == -4000

    assert (await client.delete(f"/transactions/{tx['id']}")).status_code == 204
    assert (await client.get("/transactions")).json() == []


async def test_manual_uah_uses_fx(client, session, monkeypatch) -> None:
    async def fake(d: date) -> Decimal:
        return Decimal("45.00")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()
    acc = await _acc(session, "UAH")
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -45000,
        "occurred_at": "2026-07-29T12:00:00Z", "merchant": "Uklon",
    })
    body = r.json()
    assert body["amount_base_minor"] == -1000 and body["currency"] == "UAH"


async def test_filter_period(client, session) -> None:
    acc = await _acc(session)
    for day, amt in [("2026-07-01", -100), ("2026-07-15", -200), ("2026-08-01", -300)]:
        await client.post("/transactions", json={
            "account_id": acc, "amount_minor": amt, "occurred_at": f"{day}T10:00:00Z",
        })
    r = await client.get("/transactions", params={"from": "2026-07-01", "to": "2026-07-31"})
    assert [t["amount_minor"] for t in r.json()] == [-200, -100]


async def test_patch_recalculates_by_stored_rate(client, session, monkeypatch) -> None:
    """Главное свойство задачи: база считается по СОХРАНЁННОМУ курсу, не по сегодняшнему."""
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", _rate("45.00"))
    fx._cache.clear()
    acc = await _acc(session, "UAH")
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -45000,
        "occurred_at": "2026-07-29T12:00:00Z", "merchant": "Uklon",
    })
    tx = r.json()
    assert tx["amount_base_minor"] == -1000

    # курс «сегодня» уехал вдвое — на уже записанную операцию это влиять не должно
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", _rate("90.00"))
    fx._cache.clear()

    r = await client.patch(f"/transactions/{tx['id']}", json={"amount_minor": -90000})
    assert r.status_code == 200
    # -90000 / 45.00 == -2000 (сохранённый курс); по новому курсу было бы -1000
    assert r.json()["amount_base_minor"] == -2000


async def test_patch_ignores_explicit_nulls(client, session) -> None:
    cat = Category(name="Еда")
    session.add(cat)
    await session.commit()
    acc = await _acc(session)
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -3490, "occurred_at": "2026-07-29T12:00:00Z",
        "merchant": "REWE", "note": "ужин", "category_id": str(cat.id),
    })
    tx = r.json()
    assert tx["category_id"] == str(cat.id)

    for field in ("merchant", "note", "amount_minor", "occurred_at"):
        r = await client.patch(f"/transactions/{tx['id']}", json={field: None})
        assert r.status_code == 200, f"{field}=null дал {r.status_code}"

    body = r.json()
    assert body["merchant"] == "REWE" and body["note"] == "ужин"
    assert body["amount_minor"] == -3490 and body["amount_base_minor"] == -3490

    # category_id — легитимно nullable, им сбрасывают категорию
    r = await client.patch(f"/transactions/{tx['id']}", json={"category_id": None})
    assert r.status_code == 200
    assert r.json()["category_id"] is None


async def test_post_unknown_account_404(client, session) -> None:
    r = await client.post("/transactions", json={
        "account_id": str(uuid.uuid4()), "amount_minor": -100,
        "occurred_at": "2026-07-29T12:00:00Z",
    })
    assert r.status_code == 404
    assert r.json()["detail"] == "счёт не найден"


async def test_patch_and_delete_unknown_404(client, session) -> None:
    missing = uuid.uuid4()
    r = await client.patch(f"/transactions/{missing}", json={"merchant": "x"})
    assert r.status_code == 404
    assert r.json()["detail"] == "операция не найдена"
    assert (await client.delete(f"/transactions/{missing}")).status_code == 404


async def test_fx_unavailable_returns_503(client, session) -> None:
    acc = await _acc(session, "GBP")  # Unsupported currency
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -100, "occurred_at": "2026-07-29T12:00:00Z",
    })
    assert r.status_code == 503
    assert "курс недоступен" in r.json()["detail"]


async def test_delete_cascades_pair(client, session) -> None:
    from app.models import Account, Transaction
    from app.pockets import get_or_create
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    pocket = await get_or_create(session, acc.id, "Sparen")
    a = Transaction(account_id=acc.id, amount_minor=-100, currency="EUR", amount_base_minor=-100,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc), source="manual", kind="transfer")
    b = Transaction(account_id=pocket.id, amount_minor=100, currency="EUR", amount_base_minor=100,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc), source="manual", kind="transfer")
    session.add_all([a, b])
    await session.flush()
    a.matched_transaction_id, b.matched_transaction_id = b.id, a.id
    await session.commit()
    assert (await client.delete(f"/transactions/{a.id}")).status_code == 204
    assert (await client.get("/transactions")).json() == []


async def test_patch_guard_on_transfer(client, session) -> None:
    from app.models import Account, Transaction
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    t = Transaction(account_id=acc.id, amount_minor=-100, currency="EUR", amount_base_minor=-100,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc), source="manual", kind="transfer")
    session.add(t)
    await session.commit()
    assert (await client.patch(f"/transactions/{t.id}", json={"amount_minor": -200})).status_code == 400
    assert (await client.patch(f"/transactions/{t.id}", json={"note": "ок"})).status_code == 200


async def test_unattributed_queue_and_attribute(client, session) -> None:
    from app.models import Account, Transaction
    from app.pockets import UNATTRIBUTED, get_or_create
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    unattr = await get_or_create(session, acc.id, UNATTRIBUTED)
    sparen = await get_or_create(session, acc.id, "Sparen")
    m = Transaction(account_id=unattr.id, amount_minor=-5000, currency="EUR", amount_base_minor=-5000,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc), source="csv_c24", kind="transfer")
    session.add(m)
    await session.commit()
    q = (await client.get("/transactions/unattributed")).json()
    assert len(q) == 1
    r = await client.post(f"/transactions/{m.id}/attribute", json={"pocket_id": str(sparen.id)})
    assert r.status_code == 200 and r.json()["account_id"] == str(sparen.id)
    assert (await client.get("/transactions/unattributed")).json() == []


async def test_attribute_rejects_foreign_parent(client, session) -> None:
    """Целевая копилка должна принадлежать тому же банковскому счёту, что и
    исходная __unattributed__-копилка — иначе деньги «утекут» на чужой счёт."""
    from app.models import Account, Transaction
    from app.pockets import UNATTRIBUTED, get_or_create
    acc = Account(name="C24", currency="EUR")
    other = Account(name="Mono", currency="EUR")
    session.add_all([acc, other])
    await session.flush()
    unattr = await get_or_create(session, acc.id, UNATTRIBUTED)
    foreign_pocket = await get_or_create(session, other.id, "Sparen")
    m = Transaction(account_id=unattr.id, amount_minor=-5000, currency="EUR", amount_base_minor=-5000,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc), source="csv_c24", kind="transfer")
    session.add(m)
    await session.commit()
    r = await client.post(f"/transactions/{m.id}/attribute", json={"pocket_id": str(foreign_pocket.id)})
    assert r.status_code == 400


async def test_filter_by_absolute_month(client, session) -> None:
    """Task 5.4: ?month=YYYY-MM фильтрует операции указанного календарного месяца."""
    acc = await _acc(session)
    for day, amt in [("2026-06-30", -50), ("2026-07-01", -100), ("2026-07-15", -200), ("2026-08-01", -300)]:
        await client.post("/transactions", json={
            "account_id": acc, "amount_minor": amt, "occurred_at": f"{day}T10:00:00Z",
        })

    r = await client.get("/transactions", params={"month": "2026-07"})
    assert r.status_code == 200
    assert [t["amount_minor"] for t in r.json()] == [-200, -100]

    r = await client.get("/transactions")
    assert r.status_code == 200
    assert len(r.json()) == 4

    r = await client.get("/transactions", params={"month": "xxxx"})
    assert r.status_code == 422


async def test_attribute_rejects_non_pocket_target(client, session) -> None:
    from app.models import Account, Transaction
    from app.pockets import UNATTRIBUTED, get_or_create
    acc = Account(name="C24", currency="EUR")
    other_bank = Account(name="Mono", currency="EUR")
    session.add_all([acc, other_bank])
    await session.flush()
    unattr = await get_or_create(session, acc.id, UNATTRIBUTED)
    m = Transaction(account_id=unattr.id, amount_minor=-5000, currency="EUR", amount_base_minor=-5000,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc), source="csv_c24", kind="transfer")
    session.add(m)
    await session.commit()
    r = await client.post(f"/transactions/{m.id}/attribute", json={"pocket_id": str(acc.id)})
    assert r.status_code == 400
