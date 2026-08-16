import io
import json

from sqlalchemy import select

from app.models import Account, Category, MerchantRule, Transaction

HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
)
CSV_MOVES = HEADER + (
    'Bargeldabhebung,15.06.2026,,"-50,00 €",ING-DiBa,,,,,096,C24 Smartkonto,,,\n'
    'Sparen,13.07.2026,,"192,11 €",C24 Smartkonto,,,,Einkommensverteiler,096,Sparen,,,\n'
    'Sparen,13.07.2026,,"-192,11 €",Sparen,,,,Einkommensverteiler,096,C24 Smartkonto,,,\n'
)
CSV_UNCERTAIN = HEADER + 'Kartenzahlung,31.07.2026,,"-9,00 €",Kiosk Hugo,,,,,096,C24 Smartkonto,,,\n'
CSV_PERSON = HEADER + 'SEPA-Überweisung,20.07.2026,,"-27,50 €",Roman Antsupov,,,,,096,C24 Smartkonto,Lebensmittel,,\n'


async def _seed_c24(session) -> Account:
    acc = Account(name="C24", currency="EUR", kind="bank")
    session.add(acc)
    await session.commit()
    return acc


def _file(csv: str):
    return {"file": ("t.csv", io.BytesIO(csv.encode()), "text/csv")}


async def test_atm_becomes_cash_transfer(client, session):
    acc = await _seed_c24(session)
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(CSV_MOVES))
    assert r.status_code == 200
    txs = list(await session.scalars(select(Transaction)))
    # C24-строка снятия — transfer (не в «потрачено»)
    atm = [t for t in txs if t.amount_minor == -5000 and t.account_id == acc.id]
    assert atm and atm[0].kind == "transfer"
    # синтетическая запись на «Наличные» +50, transfer
    cash_acc = (await session.scalars(select(Account).where(Account.name == "Наличные"))).first()
    assert cash_acc is not None
    cash_tx = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash_acc.id)))
    assert cash_tx and cash_tx[0].amount_minor == 5000 and cash_tx[0].kind == "transfer"
    # Sparen (обе стороны) — transfer
    assert all(t.kind == "transfer" for t in txs if abs(t.amount_minor) == 19211)


async def test_atm_reuses_seeded_cash_account(client, session):
    """seed.py заводит «Наличные» с kind="cash". Снятие должно лечь на него,
    а не создать второй одноимённый счёт (тогда деньги уходят в счёт-призрак).
    Соседний тест этого не ловил: там «Наличных» до импорта нет вообще."""
    acc = await _seed_c24(session)
    cash = Account(name="Наличные", currency="EUR", kind="cash")
    session.add(cash)
    await session.commit()

    r = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(CSV_MOVES))
    assert r.status_code == 200

    cash_accs = list(await session.scalars(select(Account).where(Account.name == "Наличные")))
    assert len(cash_accs) == 1, f"ожидался один счёт «Наличные», стало {len(cash_accs)}"
    assert cash_accs[0].id == cash.id
    cash_tx = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    assert cash_tx and cash_tx[0].amount_minor == 5000


async def test_moves_idempotent(client, session):
    acc = await _seed_c24(session)
    await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(CSV_MOVES))
    r2 = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(CSV_MOVES))
    assert r2.json()["inserted"] == 0


async def test_uncertain_flag_and_learning(client, session):
    acc = await _seed_c24(session)
    cat = Category(name="Развлечения", c24_names=[])
    session.add(cat)
    await session.commit()

    pv = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(CSV_UNCERTAIN))
    assert pv.json()["rows"][0]["needs_category"] is True

    overrides = json.dumps([{"merchant": "Kiosk Hugo", "category_id": str(cat.id), "learn": True}])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV_UNCERTAIN), data={"overrides": overrides})
    assert r.status_code == 200
    rule = (await session.scalars(
        select(MerchantRule).where(MerchantRule.merchant_norm == "kiosk hugo"))).first()
    assert rule is not None and rule.category_id == cat.id

    pv2 = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(CSV_UNCERTAIN))
    assert pv2.json()["rows"][0]["needs_category"] is False
    assert pv2.json()["rows"][0]["category_name"] == "Развлечения"


async def test_person_transfer_always_asks(client, session):
    acc = await _seed_c24(session)
    cat = Category(name="Продукты", c24_names=["Lebensmittel"])
    session.add(cat)
    await session.commit()
    pv = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(CSV_PERSON))
    row = pv.json()["rows"][0]
    assert row["ask_always"] is True
    assert row["needs_category"] is True   # даже при наличии маппинга C24 — спрашиваем каждый раз


CSV_CASH_BY_CATEGORY = HEADER + (
    'Abbuchung,15.08.2026,,"-300,00 €",Deutsche Bank,,,,,096,C24 Smartkonto,Bargeld,,\n'
)
CSV_CASH_DEPOSIT = HEADER + (
    'Bargeldeinzahlung,10.08.2026,,"120,00 €",C24,,,,,096,C24 Smartkonto,Bargeld,,\n'
)


async def test_abbuchung_with_bargeld_category_goes_to_cash(client, session):
    acc = await _seed_c24(session)
    cash = Account(name="Наличные", currency="EUR", kind="cash")
    session.add(cash)
    await session.commit()

    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV_CASH_BY_CATEGORY))
    assert r.status_code == 200
    cash_tx = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    assert len(cash_tx) == 1 and cash_tx[0].amount_minor == 30000
    src = (await session.scalars(select(Transaction).where(
        Transaction.account_id == acc.id))).first()
    assert src.kind == "transfer"
    # обе ноги связаны — иначе роль потом нечем снять
    assert cash_tx[0].matched_transaction_id == src.id
    assert src.matched_transaction_id == cash_tx[0].id


async def test_cash_deposit_pairs_with_opposite_sign(client, session):
    acc = await _seed_c24(session)
    cash = Account(name="Наличные", currency="EUR", kind="cash")
    session.add(cash)
    await session.commit()

    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV_CASH_DEPOSIT))
    assert r.status_code == 200
    cash_tx = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    # деньги пришли на счёт из наличных → наличных стало меньше
    assert len(cash_tx) == 1 and cash_tx[0].amount_minor == -12000
