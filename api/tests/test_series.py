"""Серии накопительного баланса из транзакций (running-sum по датам, Task 5.1)."""
from datetime import date, datetime, timezone

from app.models import Account, Transaction
from app.series_service import _date_grid, account_series, accounts_total_series


async def _mk(session, acc, amount: int, occurred: date) -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=datetime(occurred.year, occurred.month, occurred.day, 12, 0, tzinfo=timezone.utc),
        source="manual", kind="regular",
    )
    session.add(t)
    return t


# --- _date_grid ----------------------------------------------------------------------

def test_date_grid_day() -> None:
    grid = _date_grid(date(2026, 7, 1), date(2026, 7, 5), "day")
    assert grid == [date(2026, 7, 1), date(2026, 7, 2), date(2026, 7, 3),
                     date(2026, 7, 4), date(2026, 7, 5)]


def test_date_grid_week_last_point_is_until() -> None:
    grid = _date_grid(date(2026, 7, 1), date(2026, 7, 20), "week")
    assert grid[0] == date(2026, 7, 1)
    assert grid[-1] == date(2026, 7, 20)
    assert grid == [date(2026, 7, 1), date(2026, 7, 8), date(2026, 7, 15), date(2026, 7, 20)]


def test_date_grid_month_calendar_and_last_point_is_until() -> None:
    grid = _date_grid(date(2026, 1, 1), date(2026, 3, 31), "month")
    assert grid[0] == date(2026, 1, 1)
    assert grid[-1] == date(2026, 3, 31)
    assert grid == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]


def test_date_grid_since_equals_until() -> None:
    assert _date_grid(date(2026, 5, 1), date(2026, 5, 1), "month") == [date(2026, 5, 1)]


# --- account_series / accounts_total_series -------------------------------------------

async def test_account_series_running_sum_by_month(session) -> None:
    acc = Account(name="C24", currency="EUR")
    other = Account(name="N26", currency="EUR")
    session.add_all([acc, other])
    await session.flush()

    await _mk(session, acc, 100000, date(2026, 1, 10))   # +1000.00
    await _mk(session, acc, -30000, date(2026, 2, 15))   # -300.00
    await _mk(session, acc, 50000, date(2026, 3, 20))    # +500.00
    await _mk(session, other, 999999, date(2026, 2, 1))  # другой счёт — не должен попасть
    await session.commit()

    series = await account_series(session, acc.id, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    assert [p["value_base_minor"] for p in series] == [0, 100000, 70000, 120000]


async def test_accounts_total_series_sums_all_accounts(session) -> None:
    acc_a = Account(name="C24", currency="EUR")
    acc_b = Account(name="Sparen", currency="EUR")
    session.add_all([acc_a, acc_b])
    await session.flush()

    await _mk(session, acc_a, 100000, date(2026, 1, 10))
    await _mk(session, acc_b, 20000, date(2026, 2, 5))
    await _mk(session, acc_a, -10000, date(2026, 3, 20))
    await session.commit()

    series = await accounts_total_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    assert [p["value_base_minor"] for p in series] == [0, 100000, 120000, 110000]
