from pathlib import Path

from app.models import Account, Category

FIX = (Path(__file__).parent / "fixtures" / "c24_sample.csv").read_bytes()

# Реальная фикстура (см. controller notes к Task 9) содержит категории C24:
# Lebensmittel (x2, строки Kiosk Hugo Berlin и Lidl), Freizeit & Unterhaltung
# (ANTHROPIC), Gehalt (Gutschrift), Weitere Einnahmen (SEPA-Überweisung).
# Маппим только Lebensmittel -> «Продукты», остальное падает в «Прочее».


async def _setup(session) -> str:
    a = Account(name="C24", currency="EUR")
    session.add_all([
        a,
        Category(name="Продукты", icon="🛒", c24_names=["Lebensmittel"]),
        Category(name="Прочее", icon="▫️", c24_names=[]),
    ])
    await session.commit()
    return str(a.id)


def _file():
    return {"file": ("tx.csv", FIX, "text/csv")}


async def test_preview(client, session) -> None:
    acc = await _setup(session)
    r = await client.post(f"/imports/c24/preview?account_id={acc}", files=_file())
    body = r.json()
    assert body["total"] == 5 and body["duplicates"] == 0
    first = body["rows"][0]
    assert first["category_name"] == "Продукты" and first["duplicate"] is False
    # Категории без маппинга (не Lebensmittel) уходят в «Прочее» и попадают в unmapped
    assert "Freizeit & Unterhaltung" in body["unmapped"]
    assert "Gehalt" in body["unmapped"]
    assert "Weitere Einnahmen" in body["unmapped"]
    assert "Lebensmittel" not in body["unmapped"]


async def test_commit_idempotent(client, session) -> None:
    acc = await _setup(session)
    r1 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=_file())).json()
    assert r1 == {"inserted": 5, "skipped": 0}
    r2 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=_file())).json()
    assert r2 == {"inserted": 0, "skipped": 5}   # повторная загрузка ничего не дублирует
    pr = (await client.post(f"/imports/c24/preview?account_id={acc}", files=_file())).json()
    assert pr["duplicates"] == 5


_HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,"
    "IBAN,BIC,Verwendungszweck,Beschreibung,Kontonummer,Kontoname,"
    "Kategorie,Unterkategorie,Bargeldabhebung\n"
)


def _twin_csv(karteneinsatz_times: list[str]) -> bytes:
    """Строки, идентичные во всём, кроме времени покупки (Karteneinsatz)."""
    rows = "".join(
        f'Kartenzahlung,27.07.2026,{t},"-5,40 €",Warnowquerung,,,,,'
        "0000000000,C24 Smartkonto,Mobilität,Maut,\n"
        for t in karteneinsatz_times
    )
    return (_HEADER + rows).encode("utf-8-sig")


async def test_commit_same_day_twins_distinct_occurred(client, session) -> None:
    # Два реальных платежа в один день, на одну сумму, одному получателю,
    # но в разное время по карте — это ДВЕ операции, обе должны вставиться.
    acc = await _setup(session)
    data = _twin_csv(["27.07.2026 06:10", "27.07.2026 15:45"])
    files = {"file": ("twins.csv", data, "text/csv")}
    r = (await client.post(f"/imports/c24/commit?account_id={acc}", files=files)).json()
    assert r == {"inserted": 2, "skipped": 0}


async def test_commit_identical_occurred_still_deduped(client, session) -> None:
    # Контроль: полностью идентичные строки (включая Karteneinsatz) — дубликат.
    acc = await _setup(session)
    data = _twin_csv(["27.07.2026 06:10", "27.07.2026 06:10"])
    files = {"file": ("dupes.csv", data, "text/csv")}
    r = (await client.post(f"/imports/c24/commit?account_id={acc}", files=files)).json()
    assert r == {"inserted": 1, "skipped": 1}


async def test_preview_explicit_prochee_mapping_not_unmapped(client, session) -> None:
    # Категория C24, явно замапленная на «Прочее» (реальный кейс: Weitere
    # Ausgaben), — это осознанный маппинг, а не «нет маппинга»: в unmapped
    # попадать не должна.
    a = Account(name="C24", currency="EUR")
    session.add_all([a, Category(name="Прочее", icon="▫️", c24_names=["Weitere Einnahmen"])])
    await session.commit()
    r = (await client.post(f"/imports/c24/preview?account_id={a.id}", files=_file())).json()
    sepa = r["rows"][4]  # SEPA-Überweisung, Kategorie = Weitere Einnahmen
    assert sepa["category_name"] == "Прочее"
    assert "Weitere Einnahmen" not in r["unmapped"]
    assert "Lebensmittel" in r["unmapped"]  # а вот эта и правда без маппинга
