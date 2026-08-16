import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.db import get_session
from app.models import Goal, Move
from app.schemas import MoveIn

router = APIRouter(prefix="/moves", tags=["moves"])


def _out(m: Move, g: Goal) -> dict:
    return {"id": str(m.id), "date": m.date.isoformat(), "goal_id": str(g.id),
            "goal_title": g.title, "goal_week_target": g.week_target,
            "goal_year_vision": g.year_vision, "title": m.title, "done": m.done,
            "done_at": m.done_at.isoformat() if m.done_at else None}


async def _with_goal(s: AsyncSession, m: Move) -> dict:
    # goal_id — FK с ondelete="CASCADE": ход не может пережить свою цель,
    # поэтому s.get здесь всегда находит цель, а не возвращает None.
    return _out(m, await s.get(Goal, m.goal_id))


@router.get("/today")
async def move_today(s: AsyncSession = Depends(get_session)) -> dict | None:
    m = await s.scalar(select(Move).where(Move.date == daytime.today()))
    return await _with_goal(s, m) if m else None


@router.post("", status_code=201)
async def create_move(body: MoveIn, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, body.goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "название хода не может быть пустым")
    today = daytime.today()
    # Быстрый путь: избегаем лишнего похода в БД в общем случае. Но это не
    # гарантия — между SELECT и INSERT может проскочить параллельный запрос
    # (двойной тап, две вкладки), поэтому ниже это же перепроверяется через
    # уникальный индекс уровня БД (uq_move_date) и ловится как IntegrityError.
    if await s.scalar(select(Move).where(Move.date == today)):
        raise HTTPException(409, "ход дня уже выбран")
    m = Move(date=today, goal_id=g.id, title=title)
    s.add(m)
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        raise HTTPException(409, "ход дня уже выбран") from None
    return _out(m, g)


@router.post("/{move_id}/done")
async def finish_move(move_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    m = await s.get(Move, move_id)
    if not m:
        raise HTTPException(404, "ход не найден")
    g = await s.get(Goal, m.goal_id)
    if m.done:
        # Момент закрытия хода — факт, случившийся один раз: повторный тап
        # не должен переписывать done_at и сдвигать прогресс цели.
        return _out(m, g)
    m.done, m.done_at = True, daytime.now()
    # Ход по цели — это и есть движение: сбрасывает флаг «без движения 3 недели».
    g.last_progress_at = m.done_at
    await s.commit()
    return _out(m, g)


@router.delete("/{move_id}", status_code=204)
async def delete_move(move_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    m = await s.get(Move, move_id)
    if not m:
        raise HTTPException(404, "ход не найден")
    await s.delete(m)
    await s.commit()
