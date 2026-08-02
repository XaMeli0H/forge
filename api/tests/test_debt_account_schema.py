from datetime import date
from app.models import Account, Debt, Transaction
from sqlalchemy import text


async def test_debt_account_and_issue_flag(session) -> None:
    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()
    d = Debt(direction="lent", counterparty="Макс", amount_minor=20000,
             currency="EUR", issued_at=date(2026, 8, 2), account_id=a.id)
    session.add(d)
    await session.flush()
    assert d.account_id == a.id


async def test_is_debt_issue_server_default(session) -> None:
    a = Account(name="A", currency="EUR")
    session.add(a)
    await session.flush()
    await session.execute(text(
        "insert into transactions (id, account_id, amount_minor, currency, amount_base_minor,"
        " fx_rate, occurred_at, merchant, note, source, status)"
        " values (gen_random_uuid(), :a, -1, 'EUR', -1, 1, now(), '', '', 'manual', 'confirmed')"
    ), {"a": str(a.id)})
    flag = await session.scalar(text("select is_debt_issue from transactions limit 1"))
    assert flag is False
