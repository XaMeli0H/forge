from app.tx_roles import ROLES, check_cash, check_compensation, check_debt_issue


def test_roles_list() -> None:
    assert ROLES == ("debt_issue", "compensation", "cash")


def _comp(**kw) -> str | None:
    base = dict(same_tx=False, anchor_kind="regular", anchor_amount_minor=-4500,
                amount_minor=4000, anchor_currency="EUR", currency="EUR")
    return check_compensation(**{**base, **kw})


def test_compensation_ok() -> None:
    assert _comp() is None


def test_compensation_rejects_self_anchor() -> None:
    assert _comp(same_tx=True) is not None


def test_compensation_rejects_compensation_as_anchor() -> None:
    assert _comp(anchor_kind="compensation") is not None


def test_compensation_rejects_currency_mismatch() -> None:
    assert _comp(currency="UAH") is not None


def test_compensation_must_be_positive() -> None:
    assert _comp(amount_minor=-100) is not None
    assert _comp(amount_minor=0) is not None


def test_compensation_anchor_must_be_expense() -> None:
    assert _comp(anchor_amount_minor=4500) is not None


def test_debt_issue_lent_is_expense() -> None:
    assert check_debt_issue(direction="lent", amount_minor=-15000,
                            currency="EUR", debt_currency="EUR") is None
    assert check_debt_issue(direction="lent", amount_minor=15000,
                            currency="EUR", debt_currency="EUR") is not None


def test_debt_issue_borrowed_is_income() -> None:
    assert check_debt_issue(direction="borrowed", amount_minor=15000,
                            currency="EUR", debt_currency="EUR") is None
    assert check_debt_issue(direction="borrowed", amount_minor=-15000,
                            currency="EUR", debt_currency="EUR") is not None


def test_debt_issue_rejects_currency_mismatch() -> None:
    assert check_debt_issue(direction="lent", amount_minor=-15000,
                            currency="UAH", debt_currency="EUR") is not None


def test_cash_rejects_zero() -> None:
    assert check_cash(amount_minor=-30000) is None
    assert check_cash(amount_minor=30000) is None
    assert check_cash(amount_minor=0) is not None
