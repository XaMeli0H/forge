from datetime import datetime, timezone

from app.models import Account, Transaction

_HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,"
    "IBAN,BIC,Verwendungszweck,Beschreibung,Kontonummer,Kontoname,"
    "Kategorie,Unterkategorie,Bargeldabhebung\n"
)


def _csv(booked: str, amount: str, merchant: str = "Rewe") -> bytes:
    row = (f'Kartenzahlung,{booked},,"{amount}",{merchant},,,,,'
           "0000000000,C24 Smartkonto,Lebensmittel,Supermarkt,\n")
    return (_HEADER + row).encode("utf-8-sig")


def _file(data: bytes):
    return {"file": ("tx.csv", data, "text/csv")}


def _manual_tx(account_id, occurred_at: str, amount_minor: int, merchant: str = "Rewe Markt") -> Transaction:
    return Transaction(
        account_id=account_id, amount_minor=amount_minor, currency="EUR",
        amount_base_minor=amount_minor,
        occurred_at=datetime.fromisoformat(occurred_at).replace(tzinfo=timezone.utc),
        merchant=merchant, note="", source="manual", status="confirmed",
    )


async def test_manual_match_flags_close_row(client, session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    session.add(_manual_tx(acc.id, "2026-08-14", -4500))
    await session.commit()

    # Строка файла: 45,50 € от 15.08 — сумма в допуске 100 минор. ед., дата в допуске 1 день.
    data = _csv("15.08.2026", "-45,50 €")
    r = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(data))
    body = r.json()
    row = body["rows"][0]
    assert row["manual_match"] is not None
    assert row["manual_match"]["amount_minor"] == -4500
    assert row["manual_match"]["occurred_at"].startswith("2026-08-14")
    assert row["manual_match"]["merchant"] == "Rewe Markt"


async def test_manual_match_ignores_other_account(client, session) -> None:
    acc = Account(name="C24", currency="EUR")
    other = Account(name="Другой счёт", currency="EUR")
    session.add_all([acc, other])
    await session.flush()
    session.add(_manual_tx(other.id, "2026-08-14", -4500))
    await session.commit()

    data = _csv("15.08.2026", "-45,50 €")
    r = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(data))
    row = r.json()["rows"][0]
    assert row["manual_match"] is None


async def test_manual_match_ignores_imported_transactions(client, session) -> None:
    # Операция с тем же счётом/суммой/датой, но source="csv_c24" — это уже
    # разведено отпечатком, расширять поиск на импортированные опасно.
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    imported = _manual_tx(acc.id, "2026-08-14", -4500)
    imported.source = "csv_c24"
    session.add(imported)
    await session.commit()

    data = _csv("15.08.2026", "-45,50 €")
    r = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=_file(data))
    row = r.json()["rows"][0]
    assert row["manual_match"] is None
