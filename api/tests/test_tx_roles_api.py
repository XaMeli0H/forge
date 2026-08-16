from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Account, Category, Debt, Transaction


async def _acc(session, name="C24", currency="EUR", kind="bank") -> Account:
    a = Account(name=name, currency=currency, kind=kind)
    session.add(a)
    await session.flush()
    return a


async def _tx(session, acc, amount: int, **kw) -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency=acc.currency,
        amount_base_minor=amount, occurred_at=datetime.now(timezone.utc),
        source="manual", **kw)
    session.add(t)
    await session.flush()
    return t


async def test_compensation_copies_anchor_category(client, session) -> None:
    acc = await _acc(session)
    cat = Category(name="Кафе и рестораны", icon="🍽")
    session.add(cat)
    await session.flush()
    anchor = await _tx(session, acc, -4500, category_id=cat.id)
    comp = await _tx(session, acc, 4000)
    await session.commit()

    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "compensation"
    assert body["category_id"] == str(cat.id)
    assert body["offsets_transaction_id"] == str(anchor.id)


async def test_compensation_validation(client, session) -> None:
    acc = await _acc(session)
    anchor = await _tx(session, acc, -4500)
    comp = await _tx(session, acc, 4000)
    income = await _tx(session, acc, 9000)
    await session.commit()

    # якорь — приход, не трата
    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(income.id)})
    assert r.status_code == 400
    # сама на себя
    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(comp.id)})
    assert r.status_code == 400
    # якоря нет
    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation",
        "offsets_transaction_id": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 404
    # трату нельзя пометить компенсацией
    r = await client.post(f"/transactions/{anchor.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 400


async def test_compensation_rejects_transfer_anchor(client, session) -> None:
    # Снятие наличных (kind="transfer") в «потрачено» не входило: разреши его
    # якорем — и траты уменьшились бы ни за что.
    acc = await _acc(session)
    transfer = await _tx(session, acc, -30000, kind="transfer")
    comp = await _tx(session, acc, 4000)
    await session.commit()

    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(transfer.id)})
    assert r.status_code == 400
    got = await session.get(Transaction, comp.id)
    await session.refresh(got)
    assert got.kind == "regular" and got.offsets_transaction_id is None


async def test_cash_role_switched_to_compensation_drops_cash_pair(client, session) -> None:
    # Единственный путь, где смена роли обязана удалить парную ногу на «Наличных»:
    # без этого на счёте наличных остались бы осиротевшие деньги.
    acc = await _acc(session)
    cash = await _acc(session, name="Наличные", kind="cash")
    anchor = await _tx(session, acc, -4500)
    tx = await _tx(session, acc, 4000)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 200
    pairs = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    assert len(pairs) == 1 and pairs[0].amount_minor == -4000

    r = await client.post(f"/transactions/{tx.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 200 and r.json()["kind"] == "compensation"
    assert list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id))) == []
    got = await session.get(Transaction, tx.id)
    await session.refresh(got)
    assert got.kind == "compensation" and got.matched_transaction_id is None
    assert got.offsets_transaction_id == anchor.id


async def test_debt_issue_role(client, session) -> None:
    acc = await _acc(session)
    d = Debt(direction="lent", counterparty="Виктор", amount_minor=15000,
             currency="EUR", issued_at=datetime.now(timezone.utc).date())
    session.add(d)
    await session.flush()
    tx = await _tx(session, acc, -15000)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={
        "role": "debt_issue", "debt_id": str(d.id)})
    assert r.status_code == 200 and r.json()["kind"] == "debt"
    got = await session.get(Transaction, tx.id)
    await session.refresh(got)
    assert got.is_debt_issue is True and got.debt_id == d.id
    # выдача не считается возвратом — долг остаётся открытым
    assert (await session.get(Debt, d.id)).status == "open"


async def test_debt_issue_rejects_wrong_sign(client, session) -> None:
    acc = await _acc(session)
    d = Debt(direction="lent", counterparty="Виктор", amount_minor=15000,
             currency="EUR", issued_at=datetime.now(timezone.utc).date())
    session.add(d)
    await session.flush()
    tx = await _tx(session, acc, 15000)      # приход, а «мне должны» — расход
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={
        "role": "debt_issue", "debt_id": str(d.id)})
    assert r.status_code == 400


async def test_cash_role_creates_and_removes_pair(client, session) -> None:
    acc = await _acc(session)
    cash = await _acc(session, name="Наличные", kind="cash")
    tx = await _tx(session, acc, -30000)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 200 and r.json()["kind"] == "transfer"
    pairs = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    assert len(pairs) == 1 and pairs[0].amount_minor == 30000
    assert pairs[0].matched_transaction_id == tx.id

    # снятие роли убирает парную запись
    r = await client.delete(f"/transactions/{tx.id}/role")
    assert r.status_code == 200 and r.json()["kind"] == "regular"
    assert list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id))) == []


async def test_cash_role_reuses_seeded_cash_account(client, session) -> None:
    acc = await _acc(session)
    cash = await _acc(session, name="Наличные", kind="cash")
    tx = await _tx(session, acc, -30000)
    await session.commit()

    await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    accs = list(await session.scalars(
        select(Account).where(Account.name == "Наличные")))
    assert len(accs) == 1 and accs[0].id == cash.id


async def test_role_replaces_previous(client, session) -> None:
    acc = await _acc(session)
    await _acc(session, name="Наличные", kind="cash")
    anchor = await _tx(session, acc, -4500)
    tx = await _tx(session, acc, 4000)
    await session.commit()

    await client.post(f"/transactions/{tx.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    # смена роли на «наличные» очищает якорь компенсации
    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 200
    got = await session.get(Transaction, tx.id)
    await session.refresh(got)
    assert got.kind == "transfer" and got.offsets_transaction_id is None


async def test_unknown_role_and_missing_tx(client, session) -> None:
    acc = await _acc(session)
    tx = await _tx(session, acc, -100)
    await session.commit()
    assert (await client.post(f"/transactions/{tx.id}/role",
                              json={"role": "чепуха"})).status_code == 400
    bad = "00000000-0000-0000-0000-000000000000"
    assert (await client.post(f"/transactions/{bad}/role",
                              json={"role": "cash"})).status_code == 404
    assert (await client.delete(f"/transactions/{bad}/role")).status_code == 404


async def test_role_rejects_debt_repayment_leg(client, session) -> None:
    acc = await _acc(session)
    d = Debt(direction="lent", counterparty="Виктор", amount_minor=15000,
             currency="EUR", issued_at=datetime.now(timezone.utc).date(),
             status="closed")
    session.add(d)
    await session.flush()
    # возврат по долгу: kind="debt", is_debt_issue=False (сценарий link-debt)
    tx = await _tx(session, acc, 15000, kind="debt", debt_id=d.id)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 400
    r = await client.delete(f"/transactions/{tx.id}/role")
    assert r.status_code == 400
    assert (await session.get(Debt, d.id)).status == "closed"


async def test_cash_role_rejects_currency_mismatch(client, session) -> None:
    acc = await _acc(session, name="Монобанк", currency="UAH")
    await _acc(session, name="Наличные", kind="cash")  # EUR по умолчанию
    tx = await _tx(session, acc, -300000)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 400
    assert list(await session.scalars(
        select(Transaction).where(Transaction.account_id != acc.id))) == []


async def test_role_rejects_cash_leg_itself(client, session) -> None:
    acc = await _acc(session)
    cash = await _acc(session, name="Наличные", kind="cash")
    tx = await _tx(session, acc, -30000)
    await session.commit()
    await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    pair = (await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id))).one()

    r = await client.post(f"/transactions/{pair.id}/role", json={"role": "cash"})
    assert r.status_code == 400
    r = await client.delete(f"/transactions/{pair.id}/role")
    assert r.status_code == 400


async def test_unset_role_rejects_pocket_transfer_without_role(client, session) -> None:
    # Импортёр C24 ставит kind="transfer" на переводы в копилку (Pocket-Umbuchung,
    # Sparen) — у них нет matched_transaction_id, роли на них нет. DELETE /role не
    # должен превращать такой перевод в обычный расход.
    acc = await _acc(session)
    tx = await _tx(session, acc, -20000, kind="transfer")
    await session.commit()

    r = await client.delete(f"/transactions/{tx.id}/role")
    assert r.status_code == 400
    got = await session.get(Transaction, tx.id)
    await session.refresh(got)
    assert got.kind == "transfer"


async def test_patch_compensation_allows_only_note(client, session) -> None:
    acc = await _acc(session)
    cat = Category(name="Другое", icon="❓")
    session.add(cat)
    await session.flush()
    anchor = await _tx(session, acc, -4500)
    comp = await _tx(session, acc, 4000)
    await session.commit()
    await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})

    r = await client.patch(f"/transactions/{comp.id}", json={"category_id": str(cat.id)})
    assert r.status_code == 400
    r = await client.patch(f"/transactions/{comp.id}", json={"note": "правка заметки"})
    assert r.status_code == 200 and r.json()["note"] == "правка заметки"

