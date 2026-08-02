import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import pockets as svc
from app.db import get_session
from app.models import Account, Transaction
from app.schemas import AdjustIn, PocketIn, PocketOut, PocketPatch

router = APIRouter(prefix="/pockets", tags=["pockets"])


@router.get("", response_model=list[PocketOut])
async def list_pockets(s: AsyncSession = Depends(get_session)):
    return await svc.with_balances(s)


@router.post("", response_model=PocketOut, status_code=201)
async def create_pocket(body: PocketIn, s: AsyncSession = Depends(get_session)):
    name = body.name.strip()
    if not name or name == svc.UNATTRIBUTED:
        raise HTTPException(400, "недопустимое имя копилки")
    parent = await s.get(Account, body.parent_account_id)
    if not parent or parent.kind != "bank":
        raise HTTPException(400, "родителем копилки может быть только банковский счёт")
    p = Account(name=name, currency=parent.currency, kind="pocket",
                parent_account_id=parent.id, target_minor=body.target_minor)
    s.add(p)
    await s.commit()
    return {"id": str(p.id), "name": p.name, "balance_minor": 0, "target_minor": p.target_minor}


@router.patch("/{pocket_id}", response_model=PocketOut)
async def patch_pocket(pocket_id: uuid.UUID, body: PocketPatch, s: AsyncSession = Depends(get_session)):
    p = await s.get(Account, pocket_id)
    if not p or p.kind != "pocket":
        raise HTTPException(404, "копилка не найдена")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        data["name"] = data["name"].strip()
        if data["name"] == svc.UNATTRIBUTED:
            raise HTTPException(400, "недопустимое имя копилки")
    for k, v in data.items():
        setattr(p, k, v)
    await s.commit()
    bal = await s.scalar(select(func.coalesce(func.sum(Transaction.amount_minor), 0))
                         .where(Transaction.account_id == p.id))
    return {"id": str(p.id), "name": p.name, "balance_minor": int(bal), "target_minor": p.target_minor}


@router.post("/{pocket_id}/adjust", response_model=PocketOut)
async def adjust(pocket_id: uuid.UUID, body: AdjustIn, s: AsyncSession = Depends(get_session)):
    p = await s.get(Account, pocket_id)
    if not p or p.kind != "pocket":
        raise HTTPException(404, "копилка не найдена")
    bal = int(await s.scalar(select(func.coalesce(func.sum(Transaction.amount_minor), 0))
                             .where(Transaction.account_id == p.id)))
    delta = body.actual_balance_minor - bal
    if delta:
        s.add(Transaction(
            account_id=p.id, amount_minor=delta, currency=p.currency,
            amount_base_minor=delta, occurred_at=datetime.now(timezone.utc),
            merchant="Стартовый остаток", source="manual", kind="transfer"))
        await s.commit()
    return {"id": str(p.id), "name": p.name,
            "balance_minor": body.actual_balance_minor, "target_minor": p.target_minor}
