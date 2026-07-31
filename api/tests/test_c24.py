from datetime import date
from pathlib import Path

import pytest

from app.c24 import C24ParseError, parse_c24_csv

FIX = Path(__file__).parent / "fixtures" / "c24_sample.csv"


def test_parses_fixture() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    assert len(rows) == 5
    r = rows[0]
    assert r.booked == date(2026, 7, 29)
    assert r.amount_minor == -3490
    assert r.merchant == "REWE Markt GmbH"
    assert r.purpose == "Einkauf Danke"
    assert r.c24_category == "Lebensmittel"
    assert r.raw["IBAN"] == "DE89370400440532013000"
    # raw preserves every official column, incl. ones we don't map
    assert r.raw["BIC"] == "COBADEFFXXX"
    assert r.raw["Unterkategorie"] == "Supermarkt"
    assert rows[2].amount_minor == 320000


def test_empty_unterkategorie_kept_in_raw() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    # ACME Gehalt row has an empty Unterkategorie
    assert rows[2].raw["Unterkategorie"] == ""
    assert rows[2].c24_category == "Gehalt"


def test_latin1_fallback() -> None:
    data = FIX.read_bytes().decode().replace("Überweisung", "Überweisung").encode("latin-1")
    assert len(parse_c24_csv(data)) == 5


def test_skips_rows_with_empty_booked_date() -> None:
    csv = (
        "Transaktionstyp;Buchungsdatum;Betrag;Zahlungsempfänger;"
        "IBAN;BIC;Verwendungszweck;Beschreibung;Kategorie;Unterkategorie\n"
        "Lastschrift;29.07.2026;-34,90;REWE Markt GmbH;DE1;X;Einkauf;;Lebensmittel;Supermarkt\n"
        "Summe;;-34,90;;;;;;;\n"
    ).encode("utf-8")
    rows = parse_c24_csv(csv)
    assert len(rows) == 1


def test_unknown_headers_raise() -> None:
    with pytest.raises(C24ParseError) as e:
        parse_c24_csv(b"foo;bar\n1;2\n")
    assert "foo" in str(e.value)
