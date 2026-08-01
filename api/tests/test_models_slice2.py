from datetime import date, datetime, timezone

from sqlalchemy import text

from app.models import Account, Debt, Transaction


async def test_new_columns_and_debt(session) -> None:
    c24 = Account(name="C24", currency="EUR")
    session.add(c24)
    await session.flush()
    p = Account(name="Sparen", currency="EUR", kind="pocket",
                parent_account_id=c24.id, target_minor=120000)
    d = Debt(direction="lent", counterparty="Макс", amount_minor=20000,
             currency="EUR", issued_at=date(2026, 8, 1))
    session.add_all([p, d])
    await session.flush()
    t = Transaction(account_id=c24.id, amount_minor=-100, currency="EUR",
                    amount_base_minor=-100,
                    occurred_at=datetime(2026, 8, 1, 12, 0, 0, tzinfo=timezone.utc),
                    source="manual", debt_id=d.id, kind="debt")
    session.add(t)
    await session.flush()
    assert p.parent_account_id == c24.id and d.status == "open" and t.kind == "debt"


async def test_kind_server_default(session) -> None:
    acc = Account(name="A", currency="EUR")
    session.add(acc)
    await session.flush()
    await session.execute(text(
        "insert into transactions (id, account_id, amount_minor, currency, amount_base_minor,"
        " fx_rate, occurred_at, merchant, note, source, status)"
        " values (gen_random_uuid(), :a, -1, 'EUR', -1, 1, now(), '', '', 'manual', 'confirmed')"
    ), {"a": str(acc.id)})
    kind = await session.scalar(text("select kind from transactions limit 1"))
    assert kind == "regular"
