from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app import fx
from app.models import Account, Transaction

MERCHANT = "Калибровка"


async def _acc(session, name="C24", currency="EUR", kind="bank", parent=None) -> Account:
    a = Account(name=name, currency=currency, kind=kind,
                parent_account_id=parent.id if parent else None)
    session.add(a)
    await session.commit()
    return a


async def _tx(session, acc: Account, amount: int) -> None:
    session.add(Transaction(
        account_id=acc.id, amount_minor=amount, currency=acc.currency,
        amount_base_minor=amount, occurred_at=datetime(2026, 8, 1, tzinfo=timezone.utc),
        merchant="исходная", source="manual"))
    await session.commit()


async def _balance(session, account_id) -> int:
    return int(await session.scalar(
        select(func.coalesce(func.sum(Transaction.amount_minor), 0))
        .where(Transaction.account_id == account_id)))


async def _corrections(session) -> list[Transaction]:
    return list(await session.scalars(
        select(Transaction).where(Transaction.merchant == MERCHANT)))


async def test_calibrate_up_creates_correction(client, session) -> None:
    acc = await _acc(session)
    await _tx(session, acc, 100000)

    r = await client.post("/accounts/calibrate", json={
        "items": [{"account_id": str(acc.id), "actual_balance_minor": 150000}]})

    assert r.status_code == 200
    assert r.json()["applied"] == [{"account_id": str(acc.id), "delta_minor": 50000}]
    corr = await _corrections(session)
    assert len(corr) == 1
    assert corr[0].amount_minor == 50000
    assert corr[0].account_id == acc.id
    # перевод, а не трата: калибровка не должна попадать в «потрачено»
    assert corr[0].kind == "transfer" and corr[0].source == "manual"
    assert await _balance(session, acc.id) == 150000


async def test_calibrate_down_creates_negative_correction(client, session) -> None:
    acc = await _acc(session, name="Наличные", kind="cash")
    await _tx(session, acc, 55000)

    r = await client.post("/accounts/calibrate", json={
        "items": [{"account_id": str(acc.id), "actual_balance_minor": 38000}]})

    assert r.json()["applied"][0]["delta_minor"] == -17000
    assert await _balance(session, acc.id) == 38000


async def test_calibrate_matching_balance_creates_nothing(client, session) -> None:
    acc = await _acc(session)
    await _tx(session, acc, 100000)

    r = await client.post("/accounts/calibrate", json={
        "items": [{"account_id": str(acc.id), "actual_balance_minor": 100000}]})

    assert r.json()["applied"] == [{"account_id": str(acc.id), "delta_minor": 0}]
    assert await _corrections(session) == []


async def test_calibrate_batch_covers_bank_pocket_and_cash(client, session) -> None:
    bank = await _acc(session)
    pocket = await _acc(session, name="Apple", kind="pocket", parent=bank)
    cash = await _acc(session, name="Наличные", kind="cash")
    await _tx(session, bank, 143300)
    await _tx(session, pocket, 158300)
    await _tx(session, cash, 55000)

    r = await client.post("/accounts/calibrate", json={"items": [
        {"account_id": str(bank.id), "actual_balance_minor": 143300},
        {"account_id": str(pocket.id), "actual_balance_minor": 160000},
        {"account_id": str(cash.id), "actual_balance_minor": 38000},
    ]})

    assert r.status_code == 200
    assert [i["delta_minor"] for i in r.json()["applied"]] == [0, 1700, -17000]
    assert await _balance(session, bank.id) == 143300
    assert await _balance(session, pocket.id) == 160000
    assert await _balance(session, cash.id) == 38000


async def test_calibrate_unknown_account_applies_nothing(client, session) -> None:
    """Пакет атомарен: одна плохая строка не должна оставить половину правок."""
    acc = await _acc(session)
    await _tx(session, acc, 100000)
    acc_id = acc.id     # после отката объект протухнет, id держим отдельно

    r = await client.post("/accounts/calibrate", json={"items": [
        {"account_id": str(acc_id), "actual_balance_minor": 150000},
        {"account_id": "00000000-0000-0000-0000-000000000001", "actual_balance_minor": 1},
    ]})

    assert r.status_code == 404
    assert await _corrections(session) == []
    assert await _balance(session, acc_id) == 100000


async def test_calibrate_inactive_account_rejected(client, session) -> None:
    acc = await _acc(session)
    acc.is_active = False
    await session.commit()

    r = await client.post("/accounts/calibrate", json={
        "items": [{"account_id": str(acc.id), "actual_balance_minor": 1}]})

    assert r.status_code == 404


async def test_calibrate_duplicate_account_rejected(client, session) -> None:
    """Вторая строка того же счёта считала бы разницу от устаревшего баланса."""
    acc = await _acc(session)
    await _tx(session, acc, 100000)

    r = await client.post("/accounts/calibrate", json={"items": [
        {"account_id": str(acc.id), "actual_balance_minor": 150000},
        {"account_id": str(acc.id), "actual_balance_minor": 170000},
    ]})

    assert r.status_code == 400
    assert await _corrections(session) == []


async def test_calibrate_empty_items_rejected(client, session) -> None:
    assert (await client.post("/accounts/calibrate", json={"items": []})).status_code == 422


async def test_calibrate_uah_converts_base(client, session, monkeypatch) -> None:
    async def rate(d: date) -> Decimal:
        return Decimal("45.00")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", rate)
    fx._cache.clear()
    acc = await _acc(session, name="Монобанк", currency="UAH")

    r = await client.post("/accounts/calibrate", json={
        "items": [{"account_id": str(acc.id), "actual_balance_minor": 45000}]})

    assert r.status_code == 200
    corr = await _corrections(session)
    assert corr[0].amount_minor == 45000 and corr[0].currency == "UAH"
    assert corr[0].amount_base_minor == 1000     # 450 ₴ по 45 ₴/€ = 10 €


async def test_calibrated_amount_stays_out_of_spent(client, session) -> None:
    acc = await _acc(session)
    await _tx(session, acc, 100000)
    await client.post("/accounts/calibrate", json={
        "items": [{"account_id": str(acc.id), "actual_balance_minor": 20000}]})

    spent = (await client.get("/summary")).json()["month"]["spent_base_minor"]
    assert spent == 0
