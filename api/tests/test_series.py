"""Серии накопительного баланса из транзакций (running-sum по датам, Task 5.1)
и инвест-серии/капитал из лога стоимости (forward-fill, Task 5.2)."""
from datetime import date, datetime, timezone
from decimal import Decimal

from app.models import Account, Investment, InvestmentValueLog, Transaction
from app.series_service import (
    _date_grid, account_series, accounts_total_series, capital_series,
    investment_cost_series, investment_series, investments_cost_series, investments_series,
)


async def _mk(session, acc, amount: int, occurred: date) -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=datetime(occurred.year, occurred.month, occurred.day, 12, 0, tzinfo=timezone.utc),
        source="manual", kind="regular",
    )
    session.add(t)
    return t


async def _mk_log(
    session, inv, value_base_minor: int, at: date, cost_base_minor: int = 0,
) -> InvestmentValueLog:
    log = InvestmentValueLog(
        investment_id=inv.id,
        at=datetime(at.year, at.month, at.day, 12, 0, tzinfo=timezone.utc),
        value_minor=value_base_minor,
        cost_minor=0,
        value_base_minor=value_base_minor,
        cost_base_minor=cost_base_minor,
    )
    session.add(log)
    return log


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


async def test_accounts_total_series_ignores_inactive_accounts(session) -> None:
    """Архивный счёт (is_active=False) с ненулевым балансом не должен попадать в
    accounts_total_series — иначе «Капитал» из /series разойдётся с
    balance_base_minor из /summary (который уже фильтрует Account.is_active)."""
    active = Account(name="C24", currency="EUR")
    archived = Account(name="Old", currency="EUR", is_active=False)
    session.add_all([active, archived])
    await session.flush()

    await _mk(session, active, 100000, date(2026, 1, 10))
    await _mk(session, archived, 999999, date(2026, 2, 5))  # заметно ненулевая — не должна попасть
    await session.commit()

    series = await accounts_total_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    assert [p["value_base_minor"] for p in series] == [0, 100000, 100000, 100000]


# --- investment_series / investments_series / capital_series (Task 5.2) ---------------

async def test_investment_series_forward_fill_between_two_log_entries(session) -> None:
    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=Decimal("1"))
    session.add(inv)
    await session.flush()

    await _mk_log(session, inv, 50000, date(2026, 1, 15))   # 500.00
    await _mk_log(session, inv, 80000, date(2026, 3, 10))   # 800.00
    await session.commit()

    series = await investment_series(session, inv.id, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    # до первой записи — 0; между записями держим последнее известное значение
    assert [p["value_base_minor"] for p in series] == [0, 50000, 50000, 80000]


async def test_investments_series_sums_forward_fill_across_positions(session) -> None:
    aapl = Investment(kind="stock", name="Apple", currency="USD", quantity=Decimal("1"))
    btc = Investment(kind="other", name="Bitcoin", currency="EUR", quantity=Decimal("1"))
    session.add_all([aapl, btc])
    await session.flush()

    await _mk_log(session, aapl, 50000, date(2026, 1, 15))
    await _mk_log(session, aapl, 80000, date(2026, 3, 10))
    await _mk_log(session, btc, 20000, date(2026, 2, 5))
    await session.commit()

    series = await investments_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    # Feb1: aapl=50000 (Jan15), btc=0 (запись Feb5 ещё не наступила) -> 50000
    # Mar1: aapl=50000, btc=20000 (Feb5) -> 70000
    # Mar31: aapl=80000 (Mar10), btc=20000 -> 100000
    assert [p["value_base_minor"] for p in series] == [0, 50000, 70000, 100000]


async def test_capital_series_is_accounts_total_plus_investments_pointwise(session) -> None:
    acc = Account(name="C24", currency="EUR")
    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=Decimal("1"))
    session.add_all([acc, inv])
    await session.flush()

    await _mk(session, acc, 100000, date(2026, 1, 10))
    await _mk(session, acc, 50000, date(2026, 3, 20))
    await _mk_log(session, inv, 20000, date(2026, 1, 15))
    await _mk_log(session, inv, 30000, date(2026, 3, 5))
    await session.commit()

    accounts = await accounts_total_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")
    investments = await investments_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")
    capital = await capital_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in capital] == [p["at"] for p in accounts]
    assert [p["value_base_minor"] for p in capital] == [
        a["value_base_minor"] + i["value_base_minor"] for a, i in zip(accounts, investments)
    ]
    assert [p["value_base_minor"] for p in capital] == [0, 120000, 120000, 180000]


async def test_investments_series_ignores_inactive_positions(session) -> None:
    """Закрытая/проданная позиция (is_active=False) не учитывается в
    investments_series/capital_series, даже если у неё есть записи в логе
    (зеркалит test_summary_investments_ignores_inactive из 4.1)."""
    active = Investment(kind="stock", name="Apple", currency="USD", quantity=Decimal("1"))
    sold = Investment(
        kind="stock", name="Sold", currency="USD", quantity=Decimal("1"), is_active=False,
    )
    session.add_all([active, sold])
    await session.flush()

    await _mk_log(session, active, 40000, date(2026, 1, 15))
    await _mk_log(session, sold, 999999, date(2026, 1, 15))  # заметно ненулевая — не должна попасть
    await session.commit()

    series = await investments_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")
    capital = await capital_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")

    # только активная позиция (40000), стоимость проданной игнорируется
    assert [p["value_base_minor"] for p in series] == [0, 40000, 40000, 40000]
    assert [p["value_base_minor"] for p in capital] == [0, 40000, 40000, 40000]


# --- investment_cost_series / investments_cost_series (Task 6.2) ----------------------

async def test_investment_cost_series_forward_fill_between_two_log_entries(session) -> None:
    """Зеркало test_investment_series_forward_fill_between_two_log_entries, но по
    cost_base_minor (вложенное в EUR) вместо value_base_minor (текущая стоимость)."""
    inv = Investment(kind="stock", name="Apple", currency="USD", quantity=Decimal("1"))
    session.add(inv)
    await session.flush()

    await _mk_log(session, inv, 50000, date(2026, 1, 15), cost_base_minor=40000)
    await _mk_log(session, inv, 80000, date(2026, 3, 10), cost_base_minor=60000)
    await session.commit()

    series = await investment_cost_series(session, inv.id, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    # до первой записи — 0; между записями держим последнее известное cost_base_minor
    assert [p["cost_base_minor"] for p in series] == [0, 40000, 40000, 60000]


async def test_investments_cost_series_sums_forward_fill_across_active_positions(session) -> None:
    """Зеркало test_investments_series_sums_forward_fill_across_positions +
    test_investments_series_ignores_inactive_positions: сумма по активным позициям,
    закрытая позиция игнорируется."""
    aapl = Investment(kind="stock", name="Apple", currency="USD", quantity=Decimal("1"))
    btc = Investment(kind="other", name="Bitcoin", currency="EUR", quantity=Decimal("1"))
    sold = Investment(
        kind="stock", name="Sold", currency="USD", quantity=Decimal("1"), is_active=False,
    )
    session.add_all([aapl, btc, sold])
    await session.flush()

    await _mk_log(session, aapl, 50000, date(2026, 1, 15), cost_base_minor=30000)
    await _mk_log(session, aapl, 80000, date(2026, 3, 10), cost_base_minor=30000)
    await _mk_log(session, btc, 20000, date(2026, 2, 5), cost_base_minor=15000)
    await _mk_log(session, sold, 999999, date(2026, 1, 15), cost_base_minor=999999)  # игнорируется
    await session.commit()

    series = await investments_cost_series(session, date(2026, 1, 1), date(2026, 3, 31), "month")

    assert [p["at"] for p in series] == [
        date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)]
    # Feb1: aapl cost=30000 (Jan15), btc=0 (запись Feb5 ещё не наступила) -> 30000
    # Mar1: aapl=30000, btc=15000 (Feb5) -> 45000
    # Mar31: aapl=30000 (cost не менялся записью Mar10), btc=15000 -> 45000
    assert [p["cost_base_minor"] for p in series] == [0, 30000, 45000, 45000]
