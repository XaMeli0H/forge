import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app import fx
from app.models import Account, Transaction


async def _acc(session, name="C24", cur="EUR") -> str:
    a = Account(name=name, currency=cur)
    session.add(a)
    await session.commit()
    return str(a.id)


async def test_lent_with_account_creates_expense(client, session) -> None:
    acc = await _acc(session)
    r = await client.post("/debts", json={
        "direction": "lent", "counterparty": "Макс", "amount_minor": 20000,
        "currency": "EUR", "issued_at": "2026-08-02", "account_id": acc})
    assert r.status_code == 201
    body = r.json()
    assert body["account_id"] == acc and body["account_name"] == "C24"
    # операция выдачи: расход -20000, kind=debt, is_debt_issue
    txs = (await session.scalars(select(Transaction))).all()
    assert len(txs) == 1
    t = txs[0]
    assert t.amount_minor == -20000 and t.kind == "debt" and t.is_debt_issue is True
    assert t.debt_id is not None
    # баланс счёта упал, repaid=0 (выдача не в repaid)
    assert body["repaid_minor"] == 0


async def test_borrowed_with_account_creates_income(client, session) -> None:
    acc = await _acc(session)
    r = await client.post("/debts", json={
        "direction": "borrowed", "counterparty": "Банк", "amount_minor": 50000,
        "currency": "EUR", "issued_at": "2026-08-02", "account_id": acc})
    t = (await session.scalars(select(Transaction))).all()[0]
    assert t.amount_minor == 50000 and t.is_debt_issue is True


async def test_currency_inherited_from_account(client, session, monkeypatch) -> None:
    async def fake(d): return Decimal("45.00")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()
    uah = await _acc(session, "Моно", "UAH")
    r = await client.post("/debts", json={
        "direction": "lent", "counterparty": "Юля", "amount_minor": 45000,
        "currency": "EUR", "issued_at": "2026-08-02", "account_id": uah})  # шлём EUR
    assert r.json()["currency"] == "UAH"  # игнорируется, взято от счёта
    t = (await session.scalars(select(Transaction))).all()[0]
    assert t.currency == "UAH" and t.amount_base_minor == -1000  # 45000/45


async def test_no_account_no_transaction(client, session) -> None:
    r = await client.post("/debts", json={
        "direction": "lent", "counterparty": "Дед", "amount_minor": 10000,
        "currency": "EUR", "issued_at": "2026-08-02"})
    assert r.json()["account_id"] is None
    assert (await session.scalar(select(func.count(Transaction.id)))) == 0


async def test_delete_cascades_issue_keeps_returns(client, session) -> None:
    acc = await _acc(session)
    d = (await client.post("/debts", json={
        "direction": "lent", "counterparty": "Макс", "amount_minor": 20000,
        "currency": "EUR", "issued_at": "2026-08-02", "account_id": acc})).json()
    # возврат
    ret = (await client.post("/transactions", json={
        "account_id": acc, "amount_minor": 20000, "occurred_at": "2026-08-05T12:00:00Z",
        "merchant": "Макс"})).json()
    await client.post(f"/transactions/{ret['id']}/link-debt", json={"debt_id": d["id"]})
    # удаляем долг
    assert (await client.delete(f"/debts/{d['id']}")).status_code == 204
    txs = (await session.scalars(select(Transaction))).all()
    # выдача удалена, возврат остался как regular
    assert len(txs) == 1 and txs[0].id.hex == ret["id"].replace("-", "")
    assert txs[0].kind == "regular" and txs[0].debt_id is None
    assert (await client.get("/debts")).json() == []


async def test_delete_keeps_imported_issue_and_balance(client, session) -> None:
    # Основной сценарий спеки: долг заведён без счёта, ролью «выдача долга» помечена
    # настоящая строка выписки. Удаление долга не должно уносить банковскую операцию.
    acc = await _acc(session)
    d = (await client.post("/debts", json={
        "direction": "lent", "counterparty": "Мария", "amount_minor": 15000,
        "currency": "EUR", "issued_at": "2026-08-01"})).json()
    assert d["account_id"] is None
    tx = Transaction(
        account_id=uuid.UUID(acc), amount_minor=-15000, currency="EUR",
        amount_base_minor=-15000, occurred_at=datetime(2026, 8, 1, 12, tzinfo=timezone.utc),
        merchant="Maria Gheorghita", source="csv_c24", external_id="fp-maria")
    session.add(tx)
    await session.commit()
    r = await client.post(f"/transactions/{tx.id}/role",
                          json={"role": "debt_issue", "debt_id": d["id"]})
    assert r.status_code == 200 and r.json()["kind"] == "debt"

    assert (await client.delete(f"/debts/{d['id']}")).status_code == 204
    got = await session.get(Transaction, tx.id)
    assert got is not None
    await session.refresh(got)
    assert got.kind == "regular" and got.debt_id is None and got.is_debt_issue is False
    # баланс счёта не изменился: операция осталась на месте
    assert (await session.scalar(select(func.sum(Transaction.amount_minor)).where(
        Transaction.account_id == uuid.UUID(acc)))) == -15000
    assert (await client.get("/debts")).json() == []


async def test_unknown_account_404(client, session) -> None:
    r = await client.post("/debts", json={
        "direction": "lent", "counterparty": "X", "amount_minor": 100,
        "currency": "EUR", "issued_at": "2026-08-02", "account_id": str(uuid.uuid4())})
    assert r.status_code == 404
