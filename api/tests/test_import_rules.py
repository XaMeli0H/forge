"""§5 SPEC.md — автоматизация импорта C24: правила категоризации, обучение
одним флагом и мягкие (непреграждающие) дубликаты. Механика реализована в
0007/0011; здесь фиксируем поведение тестами, а не строим заново."""
import io
import json

from sqlalchemy import select

from app.models import Account, Category, MerchantRule, Transaction

HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
)


def _row(typ, date, amount, payee, purpose="", kategorie=""):
    return f'{typ},{date},,"{amount} €",{payee},,,,{purpose},096,C24 Smartkonto,{kategorie},,\n'


def _file(csv: str):
    return {"file": ("t.csv", io.BytesIO(csv.encode()), "text/csv")}


async def _seed_c24(session) -> Account:
    acc = Account(name="C24", currency="EUR", kind="bank")
    session.add(acc)
    await session.commit()
    return acc


async def test_row_without_category_is_resolved_by_merchant_rule(client, session):
    """(а) Операция без сопоставления по категории C24 прогоняется по MerchantRule
    и получает категорию — правило по получателю побеждает «нужно уточнить»."""
    acc = await _seed_c24(session)
    cat = Category(name="Кофе", c24_names=[])
    session.add(cat)
    await session.commit()
    # Правило заведено заранее (например, обучено в прошлом импорте) —
    # у C24 нет своей категории для этого получателя (Kategorie пуст).
    session.add(MerchantRule(merchant_norm="jet coffee", category_id=cat.id))
    await session.commit()

    csv = HEADER + _row("Kartenzahlung", "01.08.2026", "-3,50", "JET Coffee")
    pv = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(csv))
    row = pv.json()["rows"][0]
    assert row["needs_category"] is False
    assert row["category_name"] == "Кофе"

    r = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(csv))
    assert r.status_code == 200
    tx = (await session.scalars(select(Transaction).where(Transaction.account_id == acc.id))).first()
    assert tx.category_id == cat.id


async def test_learn_flag_creates_rule_without_separate_form(client, session):
    """(б) Правило создаётся одним флагом learn в overrides — без отдельной формы
    и без дополнительных полей, кроме merchant + category_id, которые и так
    передаются при обычном назначении категории."""
    acc = await _seed_c24(session)
    cat = Category(name="Развлечения", c24_names=[])
    session.add(cat)
    await session.commit()

    csv = HEADER + _row("Kartenzahlung", "02.08.2026", "-12,00", "Kiosk Nord")
    pv = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(csv))
    row = pv.json()["rows"][0]
    assert row["needs_category"] is True  # нет ни правила, ни маппинга C24 — надо спросить

    # Единственное, что отличает «просто разметить эту строку» от «запомнить
    # получателя навсегда» — булев флаг learn. Никакой отдельной формы/ручки.
    overrides = json.dumps([{
        "external_id": row["external_id"],
        "category_id": str(cat.id),
        "merchant": row["merchant"],
        "learn": True,
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(csv), data={"overrides": overrides})
    assert r.status_code == 200

    rule = (await session.scalars(
        select(MerchantRule).where(MerchantRule.merchant_norm == "kiosk nord"))).first()
    assert rule is not None and rule.category_id == cat.id

    # Правило теперь работает само — следующий такой же получатель уже не «уточнить».
    csv2 = HEADER + _row("Kartenzahlung", "09.08.2026", "-8,00", "Kiosk Nord")
    pv2 = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(csv2))
    row2 = pv2.json()["rows"][0]
    assert row2["needs_category"] is False
    assert row2["category_name"] == "Развлечения"


async def test_duplicate_warns_but_does_not_block_import(client, session):
    """(в) Дубликат по (дата, сумма, получатель) — предупреждение, а не блокировка:
    строка помечается duplicate=true в предпросмотре, но повторная заливка того же
    файла не роняет весь импорт — остальные, действительно новые строки того же
    прогона всё равно вставляются, и коммит не возвращает ошибку."""
    acc = await _seed_c24(session)

    first_row = _row("Kartenzahlung", "05.08.2026", "-20,00", "Rewe")
    csv1 = HEADER + first_row
    r1 = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(csv1))
    assert r1.status_code == 200
    assert r1.json()["inserted"] == 1

    # Второй файл: та же строка (задваивается) + новая строка того же дня.
    new_row = _row("Kartenzahlung", "06.08.2026", "-7,00", "Bäckerei")
    csv2 = HEADER + first_row + new_row
    pv2 = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(csv2))
    rows2 = pv2.json()["rows"]
    dup_row = next(r for r in rows2 if r["merchant"] == "Rewe")
    new_row_pv = next(r for r in rows2 if r["merchant"] == "Bäckerei")
    assert dup_row["duplicate"] is True
    assert new_row_pv["duplicate"] is False

    # Пользователь ничего не «снял» (нет skip в overrides) — дубль остаётся
    # частью заливки, но и не рушит остальное: коммит проходит, новая строка
    # вставляется, задвоенная — тихо не задваивается на уровне БД.
    r2 = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=_file(csv2))
    assert r2.status_code == 200
    body = r2.json()
    assert body["inserted"] == 1  # только «Bäckerei» — новая
    assert body["skipped"] == 1   # «Rewe» не задвоилась, но и не упала с ошибкой

    txs = list(await session.scalars(select(Transaction).where(Transaction.account_id == acc.id)))
    assert len(txs) == 2
    assert {t.merchant for t in txs} == {"Rewe", "Bäckerei"}
