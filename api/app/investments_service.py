"""Обновление цен позиций (stock) от провайдера котировок."""
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import fx
from app.models import Investment, InvestmentValueLog
from app.obs import timed
from app.quotes import QuoteProvider


async def refresh_prices(s: AsyncSession, provider: QuoteProvider) -> dict:
    with timed("investments.refresh") as ctx:
        rows = (
            await s.scalars(
                select(Investment).where(
                    Investment.is_active.is_(True),
                    Investment.kind == "stock",
                    Investment.ticker.is_not(None),
                    Investment.quantity.is_not(None),
                    Investment.price_source == "auto",
                )
            )
        ).all()

        tickers = [inv.ticker for inv in rows]
        quotes = await provider.fetch_quotes(tickers)

        updated = 0
        failed: list[str] = []
        alerts: list[str] = []
        now = datetime.now(timezone.utc)

        for inv in rows:
            price = quotes.get(inv.ticker)
            if price is None:
                failed.append(inv.ticker)
                continue

            inv.unit_price_minor = price
            inv.value_minor = int(Decimal(inv.quantity) * price)
            inv.last_priced_at = now
            updated += 1

            if inv.alert_price_minor is not None and inv.unit_price_minor >= inv.alert_price_minor:
                alerts.append(str(inv.id))

            try:
                value_base_minor, _rate = await fx.to_eur_minor(inv.value_minor, inv.currency, date.today())
                cost_base_minor, _rate = await fx.to_eur_minor(inv.cost_minor, inv.currency, date.today())
            except fx.FxUnavailable:
                continue

            s.add(
                InvestmentValueLog(
                    investment_id=inv.id,
                    at=now,
                    value_minor=inv.value_minor,
                    cost_minor=inv.cost_minor,
                    value_base_minor=value_base_minor,
                    cost_base_minor=cost_base_minor,
                )
            )

        await s.commit()
        ctx["updated"] = updated
        ctx["failed"] = len(failed)
        ctx["alerts"] = len(alerts)

    return {"updated": updated, "failed": failed, "alerts": alerts}
