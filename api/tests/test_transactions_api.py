import uuid
from datetime import date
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
    acc = await _acc(session, "USD")
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -100, "occurred_at": "2026-07-29T12:00:00Z",
    })
    assert r.status_code == 503
    assert "курс недоступен" in r.json()["detail"]
