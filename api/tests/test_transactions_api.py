from datetime import date
from decimal import Decimal

from app import fx
from app.models import Account


async def _acc(session, currency="EUR") -> str:
    a = Account(name=f"t-{currency}", currency=currency)
    session.add(a)
    await session.commit()
    return str(a.id)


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
