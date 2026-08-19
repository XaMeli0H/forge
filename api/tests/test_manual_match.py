from datetime import date, datetime, timezone

from app.manual_match import FileRow, ManualCandidate, match_manual


def _dt(d: str) -> datetime:
    return datetime.fromisoformat(d).replace(tzinfo=timezone.utc)


def test_exact_match() -> None:
    row = FileRow(key="r1", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    cand = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-15"),
                            amount_minor=-4500, merchant="Rewe")
    assert match_manual([row], [cand]) == {"r1": cand}


def test_amount_tolerance_boundary() -> None:
    row = FileRow(key="r1", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    within = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-15"),
                              amount_minor=-4400, merchant="Rewe")  # разница 100
    assert match_manual([row], [within]) == {"r1": within}

    outside = ManualCandidate(id="m2", account_id="acc1", occurred_at=_dt("2026-08-15"),
                               amount_minor=-4399, merchant="Rewe")  # разница 101
    assert match_manual([row], [outside]) == {}


def test_date_tolerance_boundary() -> None:
    row = FileRow(key="r1", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    within = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-14"),
                              amount_minor=-4500, merchant="Rewe")  # разница 1 день
    assert match_manual([row], [within]) == {"r1": within}

    outside = ManualCandidate(id="m2", account_id="acc1", occurred_at=_dt("2026-08-13"),
                               amount_minor=-4500, merchant="Rewe")  # разница 2 дня
    assert match_manual([row], [outside]) == {}


def test_opposite_sign_not_matched() -> None:
    row = FileRow(key="r1", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    cand = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-15"),
                            amount_minor=4500, merchant="Rewe")
    assert match_manual([row], [cand]) == {}


def test_different_account_not_matched() -> None:
    row = FileRow(key="r1", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    cand = ManualCandidate(id="m1", account_id="acc2", occurred_at=_dt("2026-08-15"),
                            amount_minor=-4500, merchant="Rewe")
    assert match_manual([row], [cand]) == {}


def test_one_manual_does_not_take_two_rows_nearest_wins() -> None:
    # Обе строки подходят под одну ручную операцию (45,00 €, 15.08) — она
    # должна достаться ближайшей по сумме: r_close (45,10) ближе, чем r_far (44,50).
    r_close = FileRow(key="r_close", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4510)
    r_far = FileRow(key="r_far", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4450)
    cand = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-15"),
                            amount_minor=-4500, merchant="Rewe")
    result = match_manual([r_close, r_far], [cand])
    assert result == {"r_close": cand}
    assert "r_far" not in result


def test_tie_by_amount_broken_by_date() -> None:
    # Обе строки на одинаковом расстоянии по сумме (0) — выигрывает та, что
    # ближе по дате.
    r_same_day = FileRow(key="r_same_day", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    r_next_day = FileRow(key="r_next_day", account_id="acc1", booked=date(2026, 8, 16), amount_minor=-4500)
    cand = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-15"),
                            amount_minor=-4500, merchant="Rewe")
    result = match_manual([r_same_day, r_next_day], [cand])
    assert result == {"r_same_day": cand}


def test_empty_lists_do_not_crash() -> None:
    assert match_manual([], []) == {}
    row = FileRow(key="r1", account_id="acc1", booked=date(2026, 8, 15), amount_minor=-4500)
    assert match_manual([row], []) == {}
    cand = ManualCandidate(id="m1", account_id="acc1", occurred_at=_dt("2026-08-15"),
                            amount_minor=-4500, merchant="Rewe")
    assert match_manual([], [cand]) == {}
