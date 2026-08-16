from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app import fx
from app.models import Account, Transaction


async def _acc(session, currency="EUR") -> str:
    a = Account(name=f"t-{currency}", currency=currency)
    session.add(a)
    await session.commit()
    return str(a.id)


async def _debt(client, **over):
    body = {"direction": "lent", "counterparty": "Максим Петров", "amount_minor": 20000,
            "currency": "EUR", "issued_at": "2026-08-01"} | over
    r = await client.post("/debts", json=body)
    assert r.status_code == 201
    return r.json()


async def test_lifecycle_lent(client, session) -> None:
    acc = await _acc(session)
    d = await _debt(client)
    t1 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 12000, "occurred_at": "2026-08-02T12:00:00Z",
        "merchant": "Maksim Petrov"})).json()
    r = await client.post(f"/transactions/{t1['id']}/link-debt", json={"debt_id": d["id"]})
    assert r.status_code == 200
    got = (await client.get("/debts")).json()[0]
    assert got["repaid_minor"] == 12000 and got["status"] == "open"
    t2 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 8000, "occurred_at": "2026-08-03T12:00:00Z"})).json()
    await client.post(f"/transactions/{t2['id']}/link-debt", json={"debt_id": d["id"]})
    assert (await client.get("/debts")).json()[0]["status"] == "closed"     # автозакрытие
    await client.post(f"/transactions/{t2['id']}/unlink-debt")
    assert (await client.get("/debts")).json()[0]["status"] == "open"


async def test_link_currency_guard(client, session, monkeypatch) -> None:
    uah = await _acc(session, "UAH")
    d = await _debt(client)

    async def fake(_):
        return Decimal("45.00")

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()
    t = (await client.post("/transactions", json={
        "account_id": uah, "amount_minor": 45000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    r = await client.post(f"/transactions/{t['id']}/link-debt", json={"debt_id": d["id"]})
    assert r.status_code == 400 and "валюта" in r.json()["detail"]


async def test_link_rejects_non_regular_kind(client, session) -> None:
    """Нога перевода/копилки не должна переклассифицироваться в долговую операцию."""
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    t = Transaction(account_id=acc.id, amount_minor=100, currency="EUR", amount_base_minor=100,
                    occurred_at=datetime(2026, 8, 2, 12, 0, 0, tzinfo=timezone.utc), source="manual", kind="transfer")
    session.add(t)
    await session.commit()
    d = await _debt(client)
    r = await client.post(f"/transactions/{t.id}/link-debt", json={"debt_id": d["id"]})
    assert r.status_code == 400
    assert "обычную операцию" in r.json()["detail"]


async def test_suggestions_by_name(client, session) -> None:
    acc = await _acc(session)
    d = await _debt(client)                                   # Максим Петров
    await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 20000, "occurred_at": "2026-08-05T12:00:00Z",
        "merchant": "PETROV MAKSIM"})
    await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 500, "occurred_at": "2026-08-05T12:00:00Z",
        "merchant": "REWE"})
    sug = (await client.get("/debts/suggestions")).json()
    assert len(sug) == 1 and sug[0]["debt_id"] == d["id"]
    assert sug[0]["transaction"]["merchant"] == "PETROV MAKSIM"


async def test_delete_closing_repayment_reopens_debt(client, session) -> None:
    """Удаление операции, закрывшей долг, должно вернуть долг в «открытый» —
    иначе status остаётся 'closed' при repaid < amount (ложное закрытие)."""
    acc = await _acc(session)
    d = await _debt(client)                                    # amount_minor=20000
    t1 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 12000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    await client.post(f"/transactions/{t1['id']}/link-debt", json={"debt_id": d["id"]})
    t2 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 8000, "occurred_at": "2026-08-03T12:00:00Z"})).json()
    await client.post(f"/transactions/{t2['id']}/link-debt", json={"debt_id": d["id"]})
    assert (await client.get("/debts")).json()[0]["status"] == "closed"

    assert (await client.delete(f"/transactions/{t2['id']}")).status_code == 204
    got = (await client.get("/debts")).json()[0]
    assert got["status"] == "open"
    assert got["repaid_minor"] == 12000


async def test_relink_reopens_previous_debt(client, session) -> None:
    """Перепривязка покрывающей операции к другому долгу должна вернуть
    прежний долг в 'open', если без неё repaid < amount."""
    acc = await _acc(session)
    d1 = await _debt(client, counterparty="Максим Петров")
    d2 = await _debt(client, counterparty="Олег Сидоров")
    t1 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 20000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    r = await client.post(f"/transactions/{t1['id']}/link-debt", json={"debt_id": d1["id"]})
    assert r.status_code == 200
    debts = {x["id"]: x for x in (await client.get("/debts")).json()}
    assert debts[d1["id"]]["status"] == "closed"

    r = await client.post(f"/transactions/{t1['id']}/link-debt", json={"debt_id": d2["id"]})
    assert r.status_code == 200
    debts = {x["id"]: x for x in (await client.get("/debts")).json()}
    assert debts[d1["id"]]["status"] == "open"
    assert debts[d1["id"]]["repaid_minor"] == 0
    assert debts[d2["id"]]["status"] == "closed"


async def test_unlink_one_of_two_repayments_reopens_debt(client, session) -> None:
    """Долг закрыт двумя погашениями (8000+8000=16000 >= 10000). Отвязка
    одной из них оставляет repaid=8000 < 10000 — долг должен открыться."""
    acc = await _acc(session)
    d = await _debt(client, amount_minor=10000)
    t1 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 8000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    await client.post(f"/transactions/{t1['id']}/link-debt", json={"debt_id": d["id"]})
    t2 = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 8000, "occurred_at": "2026-08-03T12:00:00Z"})).json()
    await client.post(f"/transactions/{t2['id']}/link-debt", json={"debt_id": d["id"]})
    assert (await client.get("/debts")).json()[0]["status"] == "closed"

    r = await client.post(f"/transactions/{t2['id']}/unlink-debt")
    assert r.status_code == 200
    got = (await client.get("/debts")).json()[0]
    assert got["status"] == "open"
    assert got["repaid_minor"] == 8000


async def test_unlink_one_of_three_repayments_stays_closed(client, session) -> None:
    """Долг покрыт с запасом тремя погашениями (6000*3=18000 >= 10000).
    Отвязка одной оставляет repaid=12000 >= 10000 — долг должен остаться
    закрытым (безусловный 'open' — баг, который эта проверка ловит)."""
    acc = await _acc(session)
    d = await _debt(client, amount_minor=10000)
    ids = []
    for i, occurred in enumerate(["2026-08-02T12:00:00Z", "2026-08-03T12:00:00Z", "2026-08-04T12:00:00Z"]):
        t = (await client.post("/transactions", json={
            "account_id": acc, "amount_minor": 6000, "occurred_at": occurred})).json()
        await client.post(f"/transactions/{t['id']}/link-debt", json={"debt_id": d["id"]})
        ids.append(t["id"])
    assert (await client.get("/debts")).json()[0]["status"] == "closed"

    r = await client.post(f"/transactions/{ids[0]}/unlink-debt")
    assert r.status_code == 200
    got = (await client.get("/debts")).json()[0]
    assert got["status"] == "closed"
    assert got["repaid_minor"] == 12000


async def test_overdue_and_sorting(client, session) -> None:
    await _debt(client, counterparty="A", due_date=str(date.today() - timedelta(days=1)))
    await _debt(client, counterparty="B", due_date=str(date.today() + timedelta(days=30)))
    await _debt(client, counterparty="C")                     # без срока
    lst = (await client.get("/debts?status=open")).json()
    assert [x["counterparty"] for x in lst] == ["A", "B", "C"]


async def test_manual_close_reads_as_fully_repaid(client, session) -> None:
    """Закрыт руками — значит вопрос снят. Иначе карточка спорит сама с собой:
    «закрыт» при пустой полосе и «0 из 200»."""
    d = await _debt(client)
    r = await client.post(f"/debts/{d['id']}/close")

    assert r.status_code == 200
    assert r.json()["repaid_minor"] == 20000
    assert r.json()["closed_manually"] is True
    got = (await client.get("/debts")).json()[0]
    assert got["repaid_minor"] == 20000 and got["closed_manually"] is True


async def test_manual_close_counts_partial_repayments_as_manual(client, session) -> None:
    acc = await _acc(session)
    d = await _debt(client)
    t = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 5000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    await client.post(f"/transactions/{t['id']}/link-debt", json={"debt_id": d["id"]})

    got = (await client.post(f"/debts/{d['id']}/close")).json()
    assert got["repaid_minor"] == 20000 and got["closed_manually"] is True


async def test_autoclosed_debt_is_not_manual(client, session) -> None:
    acc = await _acc(session)
    d = await _debt(client)
    t = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 20000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    await client.post(f"/transactions/{t['id']}/link-debt", json={"debt_id": d["id"]})

    got = (await client.get("/debts")).json()[0]
    assert got["status"] == "closed"
    assert got["repaid_minor"] == 20000 and got["closed_manually"] is False


async def test_overpaid_debt_keeps_real_repaid(client, session) -> None:
    """Вернули больше долга — цифру не срезаем до суммы долга."""
    acc = await _acc(session)
    d = await _debt(client)
    t = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 25000, "occurred_at": "2026-08-02T12:00:00Z"})).json()
    await client.post(f"/transactions/{t['id']}/link-debt", json={"debt_id": d["id"]})

    got = (await client.get("/debts")).json()[0]
    assert got["repaid_minor"] == 25000 and got["closed_manually"] is False


async def test_reopen_returns_real_repaid(client, session) -> None:
    d = await _debt(client)
    await client.post(f"/debts/{d['id']}/close")

    got = (await client.post(f"/debts/{d['id']}/reopen")).json()
    assert got["repaid_minor"] == 0 and got["closed_manually"] is False
