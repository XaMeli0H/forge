from app.dedupe import fingerprint


def test_stable_and_normalized() -> None:
    a = fingerprint("acc1", "2026-07-29", -3490, "REWE Markt", "Einkauf Danke")
    b = fingerprint("acc1", "2026-07-29", -3490, "  rewe   markt ", "einkauf danke")
    assert a == b
    assert len(a) == 64


def test_differs() -> None:
    a = fingerprint("acc1", "2026-07-29", -3490, "REWE", "x")
    assert a != fingerprint("acc1", "2026-07-29", -3491, "REWE", "x")
    assert a != fingerprint("acc2", "2026-07-29", -3490, "REWE", "x")


def test_occurred_distinguishes_same_day_twins() -> None:
    # Два реальных платежа Warnowquerung в один день на одну сумму: без времени
    # покупки отпечатки совпадали и вторая операция молча терялась.
    base = ("acc1", "2026-07-27", -540, "Warnowquerung", "")
    a = fingerprint(*base, occurred="2026-07-27T06:10:00")
    b = fingerprint(*base, occurred="2026-07-27T15:45:00")
    assert a != b


def test_empty_occurred_keeps_legacy_fingerprint() -> None:
    # Обратная совместимость: вызовы без occurred (и с пустым occurred)
    # дают прежние отпечатки — существующие внешние ID в БД остаются валидными.
    base = ("acc1", "2026-07-29", -3490, "REWE Markt", "Einkauf Danke")
    assert fingerprint(*base) == fingerprint(*base, occurred="")
