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
