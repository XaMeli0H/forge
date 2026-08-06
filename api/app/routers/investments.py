from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app import quotes, investments_service as svc
from app.db import get_session

router = APIRouter(prefix="/investments", tags=["investments"])


@router.post("/refresh-prices")
async def refresh_prices(s: AsyncSession = Depends(get_session)):
    """Refresh investment prices from quote provider.

    Returns updated count, failed tickers, and alerts.
    If no provider is configured, returns updated=0 and provider=None.
    """
    prov = quotes.get_provider()
    if prov is None:
        return {"updated": 0, "failed": [], "alerts": [], "provider": None}
    res = await svc.refresh_prices(s, prov)
    res["provider"] = "finnhub"
    return res
