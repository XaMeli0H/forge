import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.board_order import move_within
from app.board_view import board_out, column_outs, live_columns
from app.card_ops import card_ids_of_board, card_ids_of_column, purge_attachments
from app.db import get_session
from app.models import Board, BoardColumn, Goal
from app.schemas import (
    BoardFullOut, BoardIn, BoardOut, BoardPatch, ColumnIn, ColumnMoveIn, ColumnOut, ColumnPatch,
)

router = APIRouter(tags=["boards"])

# Новая доска приезжает с колонками: пустая доска бесполезна, и первое, что
# пришлось бы сделать руками, — завести ровно эти три.
DEFAULT_COLUMNS = (("Надо", False), ("В работе", False), ("Готово", True))


async def _get_board(s: AsyncSession, board_id: uuid.UUID) -> Board:
    b = await s.get(Board, board_id)
    if not b:
        raise HTTPException(404, "доска не найдена")
    return b


async def _get_column(s: AsyncSession, column_id: uuid.UUID) -> BoardColumn:
    col = await s.get(BoardColumn, column_id)
    if not col:
        raise HTTPException(404, "колонка не найдена")
    return col


async def _check_goal(s: AsyncSession, goal_id: uuid.UUID) -> None:
    if not await s.get(Goal, goal_id):
        raise HTTPException(400, "цель не найдена")


def _clean_name(raw: str, what: str) -> str:
    name = raw.strip()
    if not name:
        raise HTTPException(400, f"название {what} не может быть пустым")
    return name


async def _next_sort_order(s: AsyncSession, model, **where) -> int:
    column = model.sort_order
    conditions = [getattr(model, k) == v for k, v in where.items()]
    top = await s.scalar(select(func.max(column)).where(*conditions))
    return 0 if top is None else int(top) + 1


@router.get("/boards", response_model=list[BoardOut])
async def list_boards(
    goal_id: uuid.UUID | None = None,
    include_archived: bool = False,
    s: AsyncSession = Depends(get_session),
) -> list[dict]:
    q = select(Board).order_by(Board.sort_order, Board.created_at)
    if goal_id is not None:
        q = q.where(Board.goal_id == goal_id)
    if not include_archived:
        q = q.where(Board.archived_at.is_(None))
    return [await board_out(s, b) for b in await s.scalars(q)]


@router.post("/boards", response_model=BoardOut, status_code=201)
async def create_board(body: BoardIn, s: AsyncSession = Depends(get_session)) -> dict:
    name = _clean_name(body.name, "доски")
    if body.goal_id is not None:
        await _check_goal(s, body.goal_id)
    b = Board(name=name, goal_id=body.goal_id,
              sort_order=await _next_sort_order(s, Board))
    s.add(b)
    await s.flush()
    for i, (col_name, is_done) in enumerate(DEFAULT_COLUMNS):
        s.add(BoardColumn(board_id=b.id, name=col_name, sort_order=i, is_done=is_done))
    await s.commit()
    await s.refresh(b)
    return await board_out(s, b)


@router.get("/boards/{board_id}/full", response_model=BoardFullOut)
async def board_full(board_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    b = await _get_board(s, board_id)
    return {**await board_out(s, b),
            "columns": await column_outs(s, await live_columns(s, b.id))}


@router.patch("/boards/{board_id}", response_model=BoardOut)
async def patch_board(
    board_id: uuid.UUID, body: BoardPatch, s: AsyncSession = Depends(get_session)
) -> dict:
    b = await _get_board(s, board_id)
    sent = body.model_fields_set
    if "name" in sent and body.name is not None:
        b.name = _clean_name(body.name, "доски")
    # goal_id присланный как null — это «отвязать от цели», а не «не трогать»:
    # различаем по факту присутствия ключа в теле запроса.
    if "goal_id" in sent:
        if body.goal_id is not None:
            await _check_goal(s, body.goal_id)
        b.goal_id = body.goal_id
    if "sort_order" in sent and body.sort_order is not None:
        b.sort_order = body.sort_order
    if "archived" in sent and body.archived is not None:
        b.archived_at = daytime.now() if body.archived else None
    await s.commit()
    await s.refresh(b)
    return await board_out(s, b)


@router.delete("/boards/{board_id}", status_code=204)
async def delete_board(board_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    b = await _get_board(s, board_id)
    # Карточки уедут каскадом, а файлы на диске — нет: собираем ключи заранее.
    await purge_attachments(s, await card_ids_of_board(s, b.id))
    await s.delete(b)
    await s.commit()


@router.post("/boards/{board_id}/columns", response_model=ColumnOut, status_code=201)
async def create_column(
    board_id: uuid.UUID, body: ColumnIn, s: AsyncSession = Depends(get_session)
) -> dict:
    b = await _get_board(s, board_id)
    col = BoardColumn(
        board_id=b.id, name=_clean_name(body.name, "колонки"), color=body.color,
        wip_limit=body.wip_limit, is_done=body.is_done,
        sort_order=await _next_sort_order(s, BoardColumn, board_id=b.id))
    s.add(col)
    await s.commit()
    await s.refresh(col)
    return (await column_outs(s, [col]))[0]


@router.patch("/columns/{column_id}", response_model=ColumnOut)
async def patch_column(
    column_id: uuid.UUID, body: ColumnPatch, s: AsyncSession = Depends(get_session)
) -> dict:
    col = await _get_column(s, column_id)
    sent = body.model_fields_set
    if "name" in sent and body.name is not None:
        col.name = _clean_name(body.name, "колонки")
    if "color" in sent and body.color is not None:
        col.color = body.color
    # null у wip_limit — «снять лимит»; ключ не прислали — «не трогать».
    if "wip_limit" in sent:
        col.wip_limit = body.wip_limit
    if "is_done" in sent and body.is_done is not None:
        col.is_done = body.is_done
    if "archived" in sent and body.archived is not None:
        col.archived_at = daytime.now() if body.archived else None
    await s.commit()
    await s.refresh(col)
    return (await column_outs(s, [col]))[0]


@router.post("/columns/{column_id}/move", response_model=list[ColumnOut])
async def move_column(
    column_id: uuid.UUID, body: ColumnMoveIn, s: AsyncSession = Depends(get_session)
) -> list[dict]:
    col = await _get_column(s, column_id)
    columns = await live_columns(s, col.board_id)
    order = move_within([c.id for c in columns], col.id, body.to_index)
    by_id = {c.id: c for c in columns}
    for i, cid in enumerate(order):
        by_id[cid].sort_order = i
    await s.commit()
    return await column_outs(s, [by_id[cid] for cid in order])


@router.delete("/columns/{column_id}", status_code=204)
async def delete_column(column_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    col = await _get_column(s, column_id)
    await purge_attachments(s, await card_ids_of_column(s, col.id))
    await s.delete(col)
    await s.commit()
