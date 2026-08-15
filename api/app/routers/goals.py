import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.goals_calc import days_left, progress, remaining
from app.models import Account, Goal, Transaction
from app.schemas import GoalIn, GoalOut, GoalPatch

router = APIRouter(prefix="/goals", tags=["goals"])

_STATUSES = {"active", "done"}
# Обнулять можно только эти поля; для остальных null в PATCH означает
# «не трогать», иначе прилетел бы NOT NULL из БД.
_NULLABLE = {"due_date", "pocket_id"}


async def _pocket_state(s: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, tuple[str, int]]:
    """Имя и баланс каждой привязанной копилки — одним запросом на весь список."""
    if not ids:
        return {}
    rows = (await s.execute(
        select(Account.id, Account.name, func.coalesce(func.sum(Transaction.amount_minor), 0))
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.id.in_(ids))
        .group_by(Account.id, Account.name)
    )).all()
    return {r[0]: (r[1], int(r[2])) for r in rows}


async def _check_pocket(s: AsyncSession, pocket_id: uuid.UUID) -> None:
    a = await s.get(Account, pocket_id)
    if not a or a.kind != "pocket":
        raise HTTPException(400, "копилка не найдена")


def _out(g: Goal, pockets: dict[uuid.UUID, tuple[str, int]], today: date) -> dict:
    # Привязанная копилка — источник правды по накопленному; saved_minor у такой
    # цели остаётся в БД, но наружу не показывается.
    name, saved = None, g.saved_minor
    if g.pocket_id is not None and g.pocket_id in pockets:
        name, saved = pockets[g.pocket_id]
    return {
        "id": g.id, "title": g.title, "target_minor": g.target_minor, "currency": g.currency,
        "due_date": g.due_date, "pocket_id": g.pocket_id, "pocket_name": name,
        "saved_minor": saved, "status": g.status, "note": g.note,
        "pct": progress(saved, g.target_minor),
        "remaining_minor": remaining(saved, g.target_minor),
        "days_left": days_left(g.due_date, today),
    }


async def _one(s: AsyncSession, g: Goal) -> dict:
    pockets = await _pocket_state(s, {g.pocket_id} if g.pocket_id else set())
    return _out(g, pockets, date.today())


@router.get("", response_model=list[GoalOut])
async def list_goals(s: AsyncSession = Depends(get_session)) -> list[dict]:
    goals = list(await s.scalars(
        select(Goal).order_by(Goal.status == "done", Goal.created_at.desc())
    ))
    pockets = await _pocket_state(s, {g.pocket_id for g in goals if g.pocket_id})
    today = date.today()
    return [_out(g, pockets, today) for g in goals]


@router.post("", response_model=GoalOut, status_code=201)
async def create_goal(body: GoalIn, s: AsyncSession = Depends(get_session)) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "название цели не может быть пустым")
    if body.pocket_id is not None:
        await _check_pocket(s, body.pocket_id)
    g = Goal(**{**body.model_dump(), "title": title})
    s.add(g)
    await s.commit()
    await s.refresh(g)
    return await _one(s, g)


@router.patch("/{goal_id}", response_model=GoalOut)
async def patch_goal(goal_id: uuid.UUID, body: GoalPatch, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items()
            if v is not None or k in _NULLABLE}
    if "title" in data:
        data["title"] = data["title"].strip()
        if not data["title"]:
            raise HTTPException(400, "название цели не может быть пустым")
    if "status" in data and data["status"] not in _STATUSES:
        raise HTTPException(400, "недопустимый статус цели")
    if data.get("pocket_id") is not None:
        await _check_pocket(s, data["pocket_id"])
    for k, v in data.items():
        setattr(g, k, v)
    await s.commit()
    return await _one(s, g)


@router.post("/{goal_id}/done", response_model=GoalOut)
async def finish_goal(goal_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    g.status = "done"
    await s.commit()
    return await _one(s, g)


@router.delete("/{goal_id}", status_code=204)
async def delete_goal(goal_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    await s.delete(g)
    await s.commit()
