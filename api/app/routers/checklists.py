import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.board_view import card_out
from app.card_ops import card_from_item, sync_card_with_item
from app.db import get_session
from app.models import Card, CardChecklist, ChecklistItem
from app.schemas import (
    CardOut, ChecklistIn, ChecklistItemOut, ChecklistOut, ChecklistPatchIn, ItemIn, ItemPatch,
)

router = APIRouter(tags=["checklists"])


async def _get_card(s: AsyncSession, card_id: uuid.UUID) -> Card:
    c = await s.get(Card, card_id)
    if not c:
        raise HTTPException(404, "карточка не найдена")
    return c


async def _get_checklist(s: AsyncSession, checklist_id: uuid.UUID) -> CardChecklist:
    cl = await s.get(CardChecklist, checklist_id)
    if not cl:
        raise HTTPException(404, "чек-лист не найден")
    return cl


async def _get_item(s: AsyncSession, item_id: uuid.UUID) -> ChecklistItem:
    item = await s.get(ChecklistItem, item_id)
    if not item:
        raise HTTPException(404, "пункт не найден")
    return item


def _clean(raw: str, what: str) -> str:
    value = raw.strip()
    if not value:
        raise HTTPException(400, f"{what} не может быть пустым")
    return value


async def _card_of_item(s: AsyncSession, item: ChecklistItem) -> Card:
    checklist = await s.get(CardChecklist, item.checklist_id)
    return await s.get(Card, checklist.card_id)


async def _checklist_out(s: AsyncSession, cl: CardChecklist) -> dict:
    """Каждый эндпоинт возвращает то, что тронул: у создания иначе неоткуда
    взять id нового чек-листа, чтобы тут же добавить в него пункт."""
    items = list(await s.scalars(
        select(ChecklistItem).where(ChecklistItem.checklist_id == cl.id)
        .order_by(ChecklistItem.sort_order, ChecklistItem.id)))
    return {"id": cl.id, "name": cl.name, "sort_order": cl.sort_order,
            "done": sum(1 for i in items if i.done), "total": len(items), "items": items}


@router.post("/cards/{card_id}/checklists", response_model=ChecklistOut, status_code=201)
async def create_checklist(
    card_id: uuid.UUID, body: ChecklistIn, s: AsyncSession = Depends(get_session)
) -> dict:
    card = await _get_card(s, card_id)
    top = await s.scalar(
        select(func.max(CardChecklist.sort_order)).where(CardChecklist.card_id == card.id))
    cl = CardChecklist(card_id=card.id, name=_clean(body.name, "название чек-листа"),
                       sort_order=0 if top is None else int(top) + 1)
    s.add(cl)
    await s.commit()
    await s.refresh(cl)
    return await _checklist_out(s, cl)


@router.patch("/checklists/{checklist_id}", response_model=ChecklistOut)
async def patch_checklist(
    checklist_id: uuid.UUID, body: ChecklistPatchIn, s: AsyncSession = Depends(get_session)
) -> dict:
    cl = await _get_checklist(s, checklist_id)
    if body.name is not None:
        cl.name = _clean(body.name, "название чек-листа")
    if body.sort_order is not None:
        cl.sort_order = body.sort_order
    await s.commit()
    return await _checklist_out(s, cl)


@router.delete("/checklists/{checklist_id}", status_code=204)
async def delete_checklist(
    checklist_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> None:
    await s.delete(await _get_checklist(s, checklist_id))
    await s.commit()


@router.post("/checklists/{checklist_id}/items", response_model=ChecklistItemOut,
             status_code=201)
async def create_item(
    checklist_id: uuid.UUID, body: ItemIn, s: AsyncSession = Depends(get_session)
) -> dict:
    cl = await _get_checklist(s, checklist_id)
    top = await s.scalar(
        select(func.max(ChecklistItem.sort_order))
        .where(ChecklistItem.checklist_id == cl.id))
    item = ChecklistItem(checklist_id=cl.id, text=_clean(body.text, "текст пункта"),
                         sort_order=0 if top is None else int(top) + 1)
    s.add(item)
    await s.commit()
    await s.refresh(item)
    return item


@router.patch("/items/{item_id}", response_model=ChecklistItemOut)
async def patch_item(
    item_id: uuid.UUID, body: ItemPatch, s: AsyncSession = Depends(get_session)
) -> dict:
    item = await _get_item(s, item_id)
    if body.text is not None:
        item.text = _clean(body.text, "текст пункта")
    if body.sort_order is not None:
        item.sort_order = body.sort_order
    if body.done is not None and body.done != item.done:
        item.done = body.done
        item.done_at = daytime.now() if body.done else None
        # Связь двусторонняя: отметил пункт — задача, рождённая из него, уехала
        # в «Готово». Иначе пункт и карточка разошлись бы с первого же клика.
        await sync_card_with_item(s, item)
    await s.commit()
    await s.refresh(item)
    return item


@router.delete("/items/{item_id}", status_code=204)
async def delete_item(item_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    await s.delete(await _get_item(s, item_id))
    await s.commit()


@router.post("/items/{item_id}/card", response_model=CardOut, status_code=201)
async def item_to_card(item_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    """Превратить пункт чек-листа в карточку на доске."""
    item = await _get_item(s, item_id)
    if item.generated_card_id is not None:
        raise HTTPException(400, "из этого пункта уже сделана карточка")
    parent = await _card_of_item(s, item)
    return await card_out(s, await card_from_item(s, item, parent))
