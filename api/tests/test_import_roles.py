import io
import json

from sqlalchemy import select

from app.models import Account, Transaction

HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
)
CSV = HEADER + (
    'Kartenzahlung,02.08.2026,,"-45,00 €",Alte Kantine,,,,,096,C24 Smartkonto,Restaurant/ Café/ Bar,,\n'
    'Echtzeit-Überweisung,02.08.2026,,"40,00 €",Roman Antsupov,,,,,096,C24 Smartkonto,Weitere Einnahmen,,\n'
    'Echtzeit-Überweisung,01.08.2026,,"-150,00 €",Maria Gheorghita,,,,,096,C24 Smartkonto,Weitere Ausgaben,,\n'
)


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


async def test_skip_survives_reimport(client, session) -> None:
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


async def test_compensation_role_from_import(client, session) -> None:
    acc = await _acc(session)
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
    assert comp.category_id == anchor.category_id
    # «потрачено» = −45 (Alte Kantine) + 40 (компенсация Roman) − 150 (Maria —
    # обычная несвязанная трата из той же выписки, роль ей не назначена) = −155
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -15500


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
