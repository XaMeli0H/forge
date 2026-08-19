"""Экран управления обученными правилами импорта (merchant_rule): список,
удаление, и то, что после удаления импорт снова спрашивает категорию —
иначе «удалил» было бы враньём, а правило продолжало бы перебивать выписку."""
import io
import uuid

from sqlalchemy import select

from app.models import Account, Category, MerchantRule

HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
)


def _row(typ, date, amount, payee, purpose="", kategorie=""):
    return f'{typ},{date},,"{amount} €",{payee},,,,{purpose},096,C24 Smartkonto,{kategorie},,\n'


def _file(csv: str):
    return {"file": ("t.csv", io.BytesIO(csv.encode()), "text/csv")}


async def test_list_returns_category_name(client, session):
    cat = Category(name="Комиссии", c24_names=[])
    session.add(cat)
    await session.commit()
    session.add(MerchantRule(merchant_norm="c24 bank", category_id=cat.id))
    await session.commit()

    r = await client.get("/merchant-rules")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["merchant_norm"] == "c24 bank"
    assert body[0]["category_name"] == "Комиссии"
    assert body[0]["category_id"] == str(cat.id)


async def test_list_sorted_by_merchant_norm(client, session):
    cat = Category(name="Прочее", c24_names=[])
    session.add(cat)
    await session.commit()
    session.add_all([
        MerchantRule(merchant_norm="zoo shop", category_id=cat.id),
        MerchantRule(merchant_norm="apple store", category_id=cat.id),
    ])
    await session.commit()

    r = await client.get("/merchant-rules")
    names = [row["merchant_norm"] for row in r.json()]
    assert names == ["apple store", "zoo shop"]


async def test_delete_removes_rule_and_import_asks_again(client, session):
    acc = Account(name="Тест-счёт", currency="EUR", kind="bank")
    cat = Category(name="Комиссии", c24_names=[])
    session.add_all([acc, cat])
    await session.commit()
    rule = MerchantRule(merchant_norm="c24 bank", category_id=cat.id)
    session.add(rule)
    await session.commit()

    csv = HEADER + _row("Entgelt", "10.08.2026", "-1,50", "C24 Bank")
    pv = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(csv))
    row = pv.json()["rows"][0]
    assert row["needs_category"] is False
    assert row["category_name"] == "Комиссии"

    r = await client.delete(f"/merchant-rules/{rule.id}")
    assert r.status_code == 204
    assert (await session.get(MerchantRule, rule.id)) is None

    pv2 = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(csv))
    row2 = pv2.json()["rows"][0]
    assert row2["needs_category"] is True
    assert row2["category_name"] is None

    remaining = list(await session.scalars(select(MerchantRule)))
    assert remaining == []


async def test_delete_missing_rule_is_404(client, session):
    r = await client.delete(f"/merchant-rules/{uuid.uuid4()}")
    assert r.status_code == 404
