import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import fx, quotes, investments_service as svc
from app.db import get_session
from app.models import Investment, InvestmentValueLog
from app.schemas import CaseImportIn, InvestmentIn, InvestmentOut, InvestmentPatch

router = APIRouter(prefix="/investments", tags=["investments"])

_KINDS = {"stock", "cs_cases", "other"}


async def _log_value(s: AsyncSession, inv: Investment) -> None:
    """Пишет строку истории на ручное изменение value_minor (для графика)."""
    if inv.value_minor <= 0:
        return
    try:
        base, _rate = await fx.to_eur_minor(inv.value_minor, inv.currency, date.today())
        cost_base, _rate = await fx.to_eur_minor(inv.cost_minor, inv.currency, date.today())
    except fx.FxUnavailable:
        return
    s.add(InvestmentValueLog(
        investment_id=inv.id, at=datetime.now(timezone.utc),
        value_minor=inv.value_minor, cost_minor=inv.cost_minor, value_base_minor=base,
        cost_base_minor=cost_base,
    ))


@router.get("", response_model=list[InvestmentOut])
async def list_investments(s: AsyncSession = Depends(get_session)) -> list[Investment]:
    return list(await s.scalars(select(Investment).order_by(Investment.name)))


@router.post("", response_model=InvestmentOut, status_code=201)
async def create_investment(body: InvestmentIn, s: AsyncSession = Depends(get_session)) -> Investment:
    if body.kind not in _KINDS:
        raise HTTPException(400, "неизвестный тип позиции")
    data = body.model_dump()
    if body.kind == "stock":
        ticker = (data.get("ticker") or "").strip()
        if not ticker or data.get("quantity") is None:
            raise HTTPException(400, "для акций нужны тикер и количество")
        data["ticker"] = ticker
    else:
        data["ticker"] = None
        data["quantity"] = None
    price_source = "auto" if body.kind == "stock" else "manual"
    inv = Investment(**data, price_source=price_source)
    s.add(inv)
    await s.flush()
    await _log_value(s, inv)
    await s.commit()
    await s.refresh(inv)
    return inv


@router.patch("/{investment_id}", response_model=InvestmentOut)
async def patch_investment(
    investment_id: uuid.UUID, body: InvestmentPatch, s: AsyncSession = Depends(get_session)
) -> Investment:
    inv = await s.get(Investment, investment_id)
    if not inv:
        raise HTTPException(404, "позиция не найдена")
    data = body.model_dump(exclude_unset=True)
    old_value = inv.value_minor
    for k, v in data.items():
        setattr(inv, k, v)
    if "value_minor" in data and inv.value_minor != old_value:
        await _log_value(s, inv)
    await s.commit()
    await s.refresh(inv)
    return inv


@router.delete("/{investment_id}", status_code=204)
async def delete_investment(investment_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    inv = await s.get(Investment, investment_id)
    if not inv:
        raise HTTPException(404, "позиция не найдена")
    await s.delete(inv)
    await s.commit()


@router.get("/symbol-search")
async def symbol_search(q: str) -> list[dict]:
    """Search for ticker symbols via the quote provider (autocomplete).

    Returns an empty list if no provider is configured.
    """
    prov = quotes.get_provider()
    return await prov.search(q) if prov else []


@router.post("/import-cases", response_model=InvestmentOut)
async def import_cases(body: CaseImportIn, s: AsyncSession = Depends(get_session)) -> Investment:
    """Импорт кейсов CS из экспорта тула: агрегирует rows в одну позицию kind=cs_cases.

    cost_minor пересчитывается из переданных rows целиком (не суммируется с прошлым импортом).
    value_minor существующей позиции не трогаем — текущей цены в экспорте нет.
    """
    total = sum(Decimal(str(r.priceBuy)) * r.quantity for r in body.rows)
    cost_minor = int((total * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))

    inv = await s.scalar(select(Investment).where(Investment.kind == "cs_cases"))
    if inv:
        inv.cost_minor = cost_minor
        inv.currency = body.currency
    else:
        inv = Investment(
            kind="cs_cases", name="CS cases", currency=body.currency,
            cost_minor=cost_minor, value_minor=0, price_source="manual",
        )
        s.add(inv)
    await s.commit()
    await s.refresh(inv)
    return inv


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
