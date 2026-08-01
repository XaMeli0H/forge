import pytest

from app.money import parse_amount_minor


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.234,56", 123456),
        ("-34,90", -3490),
        ("0,05", 5),
        ("12", 1200),
        ("−12,00", -1200),   # юникодный минус U+2212 из некоторых выгрузок
        (" 3.200,00 ", 320000),
    ],
)
def test_parse_ok(text: str, expected: int) -> None:
    assert parse_amount_minor(text) == expected


@pytest.mark.parametrize("bad", ["", "abc", "12,3,4", "1..2"])
def test_parse_fail(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_amount_minor(bad)
