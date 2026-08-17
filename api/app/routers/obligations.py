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
    return list(await s.scalars(
        select(Obligation).where(Obligation.released_at.is_(None))
        .order_by(Obligation.taken_at)))


# Ключ pg_advisory_xact_lock для инварианта «не больше LIMIT активных
# обязательств». hashtext() — недокументированная внутренняя функция
# Postgres без гарантий стабильности между мажорными версиями, поэтому
# берём собственную фиксированную константу (значение произвольное, важна
# только неизменность).
_LOCK_KEY = 0x4F424C47  # 'OBLG'


async def _lock_obligations(s: AsyncSession) -> None:
    # Строчная блокировка (FOR UPDATE) для этого инварианта недостаточна:
    # она блокирует только уже существующие строки, а вставку конкурента не
    # видит. Если A прочитал (и залочил) 4 активные строки, а B ждёт тот же
    # лок на этих же 4 строках, то после коммита A транзакция B не видит 5
    # строк (с учётом вставки A) — под READ COMMITTED повторная проверка
    # залоченных строк (EvalPlanQual) пересматривает только уже найденные
    # строки, а не фантомные вставки конкурента. B по-прежнему решает по
    # старому count=4 и тоже проходит — итог 6 вместо 5 (проверено вживую).
    # Поэтому лимит держится на advisory-локе на всю транзакцию: B не
    # начнёт свой SELECT, пока A не закоммитит, и увидит уже актуальный
    # count. Лок снимается сам в конце транзакции (commit/rollback).
    await s.execute(text("select pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})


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
    if o.released_at is not None:
        # Момент снятия — факт, случившийся один раз (как done_at у хода
        # дня): повторный release не должен переписывать released_at.
        return _out(o)
    o.released_at = daytime.now()
    await s.commit()
    return _out(o)


@router.post("/{obligation_id}/restore")
async def restore(obligation_id: uuid.UUID, force: bool = False,
                  s: AsyncSession = Depends(get_session)) -> dict:
    o = await s.get(Obligation, obligation_id)
    if not o:
        raise HTTPException(404, "обязательство не найдено")
    if o.released_at is None:
        # Уже активно — двойной тап или отставшая вкладка. Эта операция
        # ничего бы не добавила к активным, поэтому не спрашиваем «что
        # снимешь?» из-за неё: _guard_limit здесь был бы про лимит на
        # пустое место.
        return _out(o)
    await _guard_limit(s, force)
    o.released_at = None
    await s.commit()
    return _out(o)
