import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.card_ops import column_card_ids, done_column, move_card
from app.db import get_session
from app.models import BoardColumn, Card, Goal, Move
from app.schemas import MoveIn

router = APIRouter(prefix="/moves", tags=["moves"])


def _out(m: Move, g: Goal) -> dict:
    return {"id": str(m.id), "date": m.date.isoformat(), "goal_id": str(g.id),
            "goal_title": g.title, "goal_week_target": g.week_target,
            "goal_year_vision": g.year_vision, "title": m.title, "done": m.done,
            "done_at": m.done_at.isoformat() if m.done_at else None,
            "card_id": str(m.card_id) if m.card_id else None}


async def _with_goal(s: AsyncSession, m: Move) -> dict:
    # goal_id — FK с ondelete="CASCADE": ход не может пережить свою цель,
    # поэтому s.get здесь всегда находит цель, а не возвращает None.
    return _out(m, await s.get(Goal, m.goal_id))


@router.get("/today")
async def move_today(s: AsyncSession = Depends(get_session)) -> dict | None:
    m = await s.scalar(select(Move).where(Move.date == daytime.today()))
    return await _with_goal(s, m) if m else None


async def _from_card(s: AsyncSession, card_id: uuid.UUID) -> tuple[Goal, str, Card]:
    """Цель и заголовок хода, взятые у карточки.

    Цель берётся из cards.goal_id — «какой цели служит эта карточка». Прежняя
    цепочка через доску исчезла вместе с иерархией.
    """
    card = await s.get(Card, card_id)
    if not card:
        raise HTTPException(404, "карточка не найдена")
    # Сама карточка-цель ходом дня быть может: тогда цель — она и есть.
    own = await s.scalar(select(Goal).where(Goal.card_id == card.id))
    goal = own or (await s.get(Goal, card.goal_id) if card.goal_id else None)
    # §4.2 требует показывать цепочку «ход → цель недели → цель года».
    # У карточки, не привязанной к цели, такой цепочки нет.
    if goal is None:
        raise HTTPException(400, "карточка не привязана к цели — ход дня привязывается к цели")
    return goal, card.title, card


@router.post("", status_code=201)
async def create_move(body: MoveIn, s: AsyncSession = Depends(get_session)) -> dict:
    card = None
    if body.card_id is not None:
        g, title, card = await _from_card(s, body.card_id)
    elif body.goal_id is not None:
        g = await s.get(Goal, body.goal_id)
        if not g:
            raise HTTPException(404, "цель не найдена")
        title = body.title.strip()
    else:
        raise HTTPException(400, "укажи карточку или цель")
    if not title:
        raise HTTPException(400, "название хода не может быть пустым")
    today = daytime.today()
    # Быстрый путь: избегаем лишнего похода в БД в общем случае. Но это не
    # гарантия — между SELECT и INSERT может проскочить параллельный запрос
    # (двойной тап, две вкладки), поэтому ниже это же перепроверяется через
    # уникальный индекс уровня БД (uq_move_date) и ловится как IntegrityError.
    if await s.scalar(select(Move).where(Move.date == today)):
        raise HTTPException(409, "ход дня уже выбран")
    m = Move(date=today, goal_id=g.id, title=title,
             card_id=card.id if card else None)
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
    # Ход, выбранный из карточки, закрывает и саму карточку — иначе она
    # осталась бы висеть в работе при закрытом дне.
    if m.card_id is not None:
        card = await s.get(Card, m.card_id)
        if card is not None and card.column_id is not None:
            column = await s.get(BoardColumn, card.column_id)
            target = await done_column(s, column.board_id)
            if target is not None and target.id != card.column_id:
                await move_card(s, card, target, len(await column_card_ids(s, target.id)))
    return _out(m, g)


@router.delete("/{move_id}", status_code=204)
async def delete_move(move_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    m = await s.get(Move, move_id)
    if not m:
        raise HTTPException(404, "ход не найден")
    await s.delete(m)
    await s.commit()
