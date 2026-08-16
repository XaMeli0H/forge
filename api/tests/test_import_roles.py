import datetime as dt
import io
import json

from sqlalchemy import select

from app.models import Account, Category, Debt, Transaction

HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
)
CSV = HEADER + (
    'Kartenzahlung,02.08.2026,,"-45,00 €",Alte Kantine,,,,,096,C24 Smartkonto,Restaurant/ Café/ Bar,,\n'
    'Echtzeit-Überweisung,02.08.2026,,"40,00 €",Roman Antsupov,,,,,096,C24 Smartkonto,Weitere Einnahmen,,\n'
    'Echtzeit-Überweisung,01.08.2026,,"-150,00 €",Maria Gheorghita,,,,,096,C24 Smartkonto,Weitere Ausgaben,,\n'
)
# Перевод в копилку: kind="transfer", в «потрачено» не входит — роль на него ставить нельзя.
POCKET_ROW = 'Pocket-Umbuchung,03.08.2026,,"25,00 €",Sparen Pocket,,,,,096,C24 Smartkonto,,,\n'


def _file(csv: str):
    return {"file": ("t.csv", io.BytesIO(csv.encode()), "text/csv")}


async def _acc(session) -> Account:
    a = Account(name="C24", currency="EUR", kind="bank")
    session.add(a)
    await session.commit()
    return a


async def _extids(client, acc) -> dict[str, str]:
    p = (await client.post(f"/imports/c24/preview?account_id={acc.id}",
                           files=_file(CSV))).json()
    return {r["merchant"]: r["external_id"] for r in p["rows"]}


async def test_skip_excludes_row(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{"external_id": ids["Maria Gheorghita"], "skip": True}])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200 and r.json()["inserted"] == 2
    merchants = {t.merchant for t in await session.scalars(select(Transaction))}
    assert "Maria Gheorghita" not in merchants
    assert merchants == {"Alte Kantine", "Roman Antsupov"}


async def test_skip_applies_on_every_import_that_repeats_it(client, session) -> None:
    # Персистентности разметки нет: «пропустить» живёт только в теле запроса и
    # действует на ту заливку, в которой передан. Здесь skip передан оба раза —
    # тест держит дедупликацию остальных строк, а не память о пропуске.
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{"external_id": ids["Maria Gheorghita"], "skip": True}])
    await client.post(f"/imports/c24/commit?account_id={acc.id}",
                      files=_file(CSV), data={"overrides": overrides})
    await client.post(f"/imports/c24/commit?account_id={acc.id}",
                      files=_file(CSV), data={"overrides": overrides})
    merchants = [t.merchant for t in await session.scalars(select(Transaction))]
    assert merchants.count("Alte Kantine") == 1
    assert "Maria Gheorghita" not in merchants


async def test_skip_is_not_remembered_on_next_import(client, session) -> None:
    # Честная фиксация текущего поведения: во второй заливке без overrides
    # пропущенная строка приходит и попадает в базу.
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{"external_id": ids["Maria Gheorghita"], "skip": True}])
    r1 = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                           files=_file(CSV), data={"overrides": overrides})
    assert r1.json()["inserted"] == 2
    r2 = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(CSV))
    assert r2.status_code == 200 and r2.json()["inserted"] == 1
    merchants = [t.merchant for t in await session.scalars(select(Transaction))]
    assert merchants.count("Maria Gheorghita") == 1
    assert merchants.count("Alte Kantine") == 1


async def test_compensation_role_from_import(client, session) -> None:
    acc = await _acc(session)
    # категория с C24-именем строки-якоря (Alte Kantine → "Restaurant/ Café/ Bar"):
    # без неё _resolve даёт None обеим строкам, и comp.category_id == anchor.category_id
    # проходит тривиально (None == None), ничего не доказывая.
    cat = Category(name="Кафе", c24_names=["Restaurant/ Café/ Bar"])
    session.add(cat)
    await session.commit()
    ids = await _extids(client, acc)
    overrides = json.dumps([{
        "external_id": ids["Roman Antsupov"], "role": "compensation",
        "anchor_external_id": ids["Alte Kantine"],
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200

    comp = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Roman Antsupov"))).first()
    anchor = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Alte Kantine"))).first()
    assert comp.kind == "compensation"
    assert comp.offsets_transaction_id == anchor.id
    assert anchor.category_id == cat.id
    assert comp.category_id == cat.id
    # «потрачено» = −45 (Alte Kantine) + 40 (компенсация Roman) − 150 (Maria —
    # обычная несвязанная трата из той же выписки, роль ей не назначена) = −155
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -15500


async def test_compensation_without_anchor_is_ignored(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    # роль выбрана, а якорь — нет: раньше без сверки с этой заливкой это цепляло
    # компенсацию к произвольной операции с external_id IS NULL (ручные/долговые/
    # копилочные проводки); теперь роль должна просто не примениться.
    overrides = json.dumps([{"external_id": ids["Roman Antsupov"], "role": "compensation"}])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200 and r.json()["inserted"] == 3
    comp = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Roman Antsupov"))).first()
    assert comp.kind == "regular"
    assert comp.offsets_transaction_id is None
    assert comp.category_id is None


async def test_role_for_extid_outside_this_import_is_ignored(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    # extid, которого нет среди строк файла (например, из другого, более раннего
    # импорта) — роль должна тихо проигнорироваться, а не найти чужую операцию.
    overrides = json.dumps([{
        "external_id": "not-a-row-in-this-file", "role": "compensation",
        "anchor_external_id": ids["Alte Kantine"],
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200 and r.json()["inserted"] == 3
    kinds = {t.merchant: t.kind for t in await session.scalars(select(Transaction))}
    assert kinds == {"Alte Kantine": "regular", "Roman Antsupov": "regular",
                      "Maria Gheorghita": "regular"}


async def test_role_not_applied_to_transfer_row(client, session) -> None:
    # Копилочный перевод уже исключён из «потрачено»; роль поверх него превратила бы
    # его в компенсацию и начала вычитать внутреннее перемещение из трат.
    acc = await _acc(session)
    csv = CSV + POCKET_ROW
    p = (await client.post(f"/imports/c24/preview?account_id={acc.id}",
                           files=_file(csv))).json()
    ids = {r["merchant"]: r["external_id"] for r in p["rows"]}
    overrides = json.dumps([{
        "external_id": ids["Sparen Pocket"], "role": "compensation",
        "anchor_external_id": ids["Alte Kantine"],
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(csv), data={"overrides": overrides})
    assert r.status_code == 200

    tx = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Sparen Pocket"))).first()
    assert tx.kind == "transfer"
    assert tx.offsets_transaction_id is None


async def test_debt_issue_role_from_import(client, session) -> None:
    acc = await _acc(session)
    debt = Debt(direction="lent", counterparty="Maria", amount_minor=15000,
                currency="EUR", issued_at=dt.date(2026, 8, 1))
    session.add(debt)
    await session.commit()
    ids = await _extids(client, acc)
    overrides = json.dumps([{
        "external_id": ids["Maria Gheorghita"], "role": "debt_issue", "debt_id": str(debt.id),
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200

    tx = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Maria Gheorghita"))).first()
    assert tx.kind == "debt" and tx.is_debt_issue is True and tx.debt_id == debt.id
    # выдача долга — не возврат, статус долга не меняется
    await session.refresh(debt)
    assert debt.status == "open"


async def test_debt_issue_bad_debt_id_is_ignored_not_fatal(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{
        "external_id": ids["Maria Gheorghita"], "role": "debt_issue", "debt_id": "не-uuid",
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200 and r.json()["inserted"] == 3
    tx = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Maria Gheorghita"))).first()
    assert tx.kind == "regular"


async def test_bad_role_is_ignored_not_fatal(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    # якорь — приход, компенсацией к нему цепляться нельзя: строка импортируется,
    # но роль не применяется, весь импорт из-за этого падать не должен
    overrides = json.dumps([{
        "external_id": ids["Roman Antsupov"], "role": "compensation",
        "anchor_external_id": ids["Roman Antsupov"],
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200
    comp = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Roman Antsupov"))).first()
    assert comp.kind == "regular"
