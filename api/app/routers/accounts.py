from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import calibrate as svc
from app import fx
from app.db import get_session
from app.models import Account
from app.schemas import AccountOut, CalibrateIn

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
async def list_accounts(s: AsyncSession = Depends(get_session)) -> list[Account]:
    return list(await s.scalars(select(Account).where(Account.is_active).order_by(Account.name)))


@router.post("/calibrate")
async def calibrate(body: CalibrateIn, s: AsyncSession = Depends(get_session)) -> dict:
    """Подгоняет остатки под фактические — пакетом и целиком либо никак."""
    ids = [i.account_id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(400, "счёт указан дважды")

    applied = []
    for item in body.items:
        acc = await s.get(Account, item.account_id)
        if not acc or not acc.is_active:
            await s.rollback()
            raise HTTPException(404, f"счёт не найден: {item.account_id}")
        try:
            delta = await svc.apply(s, acc, item.actual_balance_minor)
        except fx.FxUnavailable as e:
            await s.rollback()
            raise HTTPException(503, f"курс недоступен: {e}") from e
        applied.append({"account_id": str(acc.id), "delta_minor": delta})

    await s.commit()
    return {"applied": applied}
