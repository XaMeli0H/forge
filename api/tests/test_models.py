from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Account, Transaction


async def test_tables_and_unique(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()

    t = dict(
        account_id=acc.id, amount_minor=-3490, currency="EUR",
        amount_base_minor=-3490,
        occurred_at=datetime(2026, 7, 29, 12, 0, 0, tzinfo=timezone.utc),
        source="csv_c24", external_id="fp1",
    )
    session.add(Transaction(**t))
    await session.flush()
    session.add(Transaction(**t))
    import pytest
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        await session.flush()
