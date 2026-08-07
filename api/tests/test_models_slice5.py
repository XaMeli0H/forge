from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import select
from app.models import Investment, InvestmentValueLog


async def test_investment_persists(session):
    inv = Investment(kind="stock", name="Apple", currency="USD", ticker="AAPL",
                     quantity=Decimal("3.5"), cost_minor=50000, unit_price_minor=20000,
                     value_minor=70000, price_source="auto")
    session.add(inv); await session.commit()
    got = (await session.scalars(select(Investment))).one()
    assert got.ticker == "AAPL" and got.quantity == Decimal("3.5") and got.value_minor == 70000
    assert got.price_source == "auto" and got.is_active is True


async def test_value_log_persists(session):
    inv = Investment(kind="cs_cases", name="CS cases", currency="USD",
                     cost_minor=95300, value_minor=92729, price_source="manual")
    session.add(inv); await session.commit()
    log = InvestmentValueLog(investment_id=inv.id, at=datetime.now(timezone.utc),
                             value_minor=92729, cost_minor=95300, value_base_minor=85000)
    session.add(log); await session.commit()
    assert (await session.scalars(select(InvestmentValueLog))).one().value_base_minor == 85000
