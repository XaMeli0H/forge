from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Account
from app.schemas import AccountOut

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
async def list_accounts(s: AsyncSession = Depends(get_session)) -> list[Account]:
    return list(await s.scalars(select(Account).where(Account.is_active).order_by(Account.name)))
