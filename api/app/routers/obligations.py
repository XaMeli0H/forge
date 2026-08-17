import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.db import get_session
from app.models import Obligation
from app.schemas import ObligationIn

router = APIRouter(prefix="/obligations", tags=["obligations"])

LIMIT = 5


def _out(o: Obligation) -> dict:
    return {"id": str(o.id), "title": o.title, "taken_at": o.taken_at.isoformat(),
            "released_at": o.released_at.isoformat() if o.released_at else None}


async def _active(s: AsyncSession) -> list[Obligation]:
    # with_for_update: проверка лимита и вставка — одна операция, а не
    # «прочитали, потом решили»: иначе два параллельных «беру» увидят один
    # и тот же count и оба пройдут мимо лимита.
    return list(await s.scalars(
        select(Obligation).where(Obligation.released_at.is_(None))
        .order_by(Obligation.taken_at).with_for_update()))


async def _lock_obligations(s: AsyncSession) -> None:
    # FOR UPDATE в _active() блокирует только уже существующие строки — саму
    # вставку конкурента оно не видит. Если A держит лок на 4 строках и B
    # ждёт тот же лок, то после коммита A строки, которые уже нашёл B (те же
    # 4), не пересчитываются — B решает по старому count и тоже проходит,
    # итог 6 вместо 5. Advisory-лок сериализует «беру»/«верни» целиком:
    # B не начнёт свой SELECT, пока A не закоммитит, и увидит уже 5 строк.
    # Снимается сам в конце транзакции (commit/rollback).
    await s.execute(text("select pg_advisory_xact_lock(hashtext('obligations'))"))


async def _guard_limit(s: AsyncSession, force: bool) -> None:
    await _lock_obligations(s)
    active = await _active(s)
    if len(active) < LIMIT or force:
        return
    raise HTTPException(409, {"message": "перегруз — что снимешь?",
                              "active": [{"id": str(o.id), "title": o.title} for o in active],
                              "limit": LIMIT})


@router.get("")
async def list_obligations(s: AsyncSession = Depends(get_session)) -> dict:
    rows = list(await s.scalars(select(Obligation).order_by(Obligation.taken_at)))
    active = [o for o in rows if o.released_at is None]
    return {"active": [_out(o) for o in active],
            "released": [_out(o) for o in rows if o.released_at is not None],
            "count": len(active), "limit": LIMIT, "over_limit": len(active) > LIMIT}


@router.post("", status_code=201)
async def take(body: ObligationIn, s: AsyncSession = Depends(get_session)) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "название обязательства не может быть пустым")
    await _guard_limit(s, body.force)
    o = Obligation(title=title, taken_at=daytime.now())
    s.add(o)
    await s.commit()
    return _out(o)


@router.post("/{obligation_id}/release")
async def release(obligation_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    o = await s.get(Obligation, obligation_id)
    if not o:
        raise HTTPException(404, "обязательство не найдено")
    o.released_at = daytime.now()
    await s.commit()
    return _out(o)


@router.post("/{obligation_id}/restore")
async def restore(obligation_id: uuid.UUID, force: bool = False,
                  s: AsyncSession = Depends(get_session)) -> dict:
    o = await s.get(Obligation, obligation_id)
    if not o:
        raise HTTPException(404, "обязательство не найдено")
    await _guard_limit(s, force)
    o.released_at = None
    await s.commit()
    return _out(o)
