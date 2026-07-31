from datetime import date, datetime
from pathlib import Path

import pytest

from app.c24 import C24ParseError, parse_c24_csv

FIX = Path(__file__).parent / "fixtures" / "c24_sample.csv"


def test_parses_fixture_with_comma_delimiter_and_bom() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    assert len(rows) == 5
    r = rows[0]
    assert r.booked == date(2026, 7, 31)
    assert r.occurred == datetime(2026, 7, 31, 13, 5)
    assert r.amount_minor == -900
    assert r.merchant == "Kiosk Hugo Berlin"
    assert r.c24_category == "Lebensmittel"
    assert r.raw["Kontonummer"] == "0000000000"
    assert r.raw["Unterkategorie"] == "Sonstiges Lebensmittel"
    # BOM-зависимо: без utf-8-sig первый заголовок был бы "﻿Transaktionstyp",
    # и обращение к "Transaktionstyp" упало бы KeyError, а колонка booked не нашлась бы.
    assert r.raw["Transaktionstyp"] == "Abbuchung"


def test_purpose_prefers_verwendungszweck_then_beschreibung() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    # Lidl row has empty Verwendungszweck but a Beschreibung
    lidl = rows[1]
    assert lidl.purpose == "Lidl sagt Danke"
    # Gutschrift row has both, Verwendungszweck wins
    gutschrift = rows[3]
    assert gutschrift.purpose == "Gehalt Juli"
    # ANTHROPIC row has neither -> empty string
    anthropic = rows[2]
    assert anthropic.purpose == ""


def test_occurred_is_none_when_karteneinsatz_empty() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    # Gutschrift and SEPA-Überweisung rows have no Karteneinsatz
    assert rows[3].occurred is None
    assert rows[4].occurred is None


def test_amount_strips_euro_sign_and_handles_thousands_and_positive() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    assert rows[3].amount_minor == 320000  # "3.200,00 €"
    assert rows[4].amount_minor == 2750  # "27,50 €" positive, no leading +
    assert rows[4].merchant == "Max Mustermann"


def test_skips_rows_with_empty_booked_date() -> None:
    # Итоговая строка «Summe» в конце экспорта не имеет даты проводки: без guard'а
    # strptime("", "%d.%m.%Y") бросил бы голый ValueError и уронил весь импорт.
    header = (
        "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,"
        "IBAN,BIC,Verwendungszweck,Beschreibung,Kontonummer,Kontoname,"
        "Kategorie,Unterkategorie,Bargeldabhebung\n"
    )
    data = (
        header
        + 'Kartenzahlung,27.07.2026,26.07.2026 07:31,"-12,08 €",McDonalds,,,,'
        "MCDONALDS 00830,0000000000,C24 Smartkonto,Restaurant,Restaurant,\n"
        + 'Summe,,,"-12,08 €",,,,,,,,,,\n'
    ).encode("utf-8-sig")
    rows = parse_c24_csv(data)
    assert len(rows) == 1
    assert rows[0].merchant == "McDonalds"


def test_semicolon_delimiter_still_supported() -> None:
    header = (
        "Transaktionstyp;Buchungsdatum;Karteneinsatz;Betrag;Zahlungsempfänger;"
        "IBAN;BIC;Verwendungszweck;Beschreibung;Kontonummer;Kontoname;"
        "Kategorie;Unterkategorie;Bargeldabhebung\n"
    )
    row = (
        "Kartenzahlung;27.07.2026;26.07.2026 07:31;-12,08 €;McDonalds;;;;"
        "MCDONALDS 00830;0000000000;C24 Smartkonto;Restaurant;Restaurant;\n"
    )
    data = (header + row).encode("utf-8-sig")
    rows = parse_c24_csv(data)
    assert len(rows) == 1
    assert rows[0].amount_minor == -1208
    assert rows[0].occurred == datetime(2026, 7, 26, 7, 31)


def test_latin1_fallback() -> None:
    # Не всякий экспорт C24 несёт BOM/UTF-8: не декодируемый как utf-8-sig файл
    # (например, старая кодировка) должен читаться через latin-1. Знак € в
    # latin-1 не кодируется, поэтому берём сумму без него.
    header = (
        "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,"
        "IBAN,BIC,Verwendungszweck,Beschreibung,Kontonummer,Kontoname,"
        "Kategorie,Unterkategorie,Bargeldabhebung\n"
    )
    row = (
        'Überweisung,26.07.2026,,"-850,00",Vermieter Müller,DE12,BIC1,Miete,,'
        "0000000000,C24 Smartkonto,Wohnen,Miete,\n"
    )
    data = (header + row).encode("latin-1")
    rows = parse_c24_csv(data)
    assert len(rows) == 1
    assert rows[0].merchant == "Vermieter Müller"
    assert rows[0].amount_minor == -85000


def test_unknown_headers_raise() -> None:
    with pytest.raises(C24ParseError) as e:
        parse_c24_csv(b"foo,bar\n1,2\n")
    assert "foo" in str(e.value)


def test_raw_preserves_every_official_column() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    r = rows[0]
    # включая колонки, которые парсер никуда не маппит
    assert r.raw["BIC"] == ""
    assert r.raw["Beschreibung"] == ""
    assert r.raw["Bargeldabhebung"] == ""
    assert r.raw["Kontoname"] == "C24 Smartkonto"
