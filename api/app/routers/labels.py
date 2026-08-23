import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Label
from app.schemas import LabelIn, LabelOut, LabelPatch

router = APIRouter(prefix="/labels", tags=["labels"])


async def _get_label(s: AsyncSession, label_id: uuid.UUID) -> Label:
    label = await s.get(Label, label_id)
    if not label:
        raise HTTPException(404, "метка не найдена")
    return label


def _clean_name(raw: str) -> str:
    name = raw.strip()
    if not name:
        raise HTTPException(400, "название метки не может быть пустым")
    return name


@router.get("", response_model=list[LabelOut])
async def list_labels(s: AsyncSession = Depends(get_session)) -> list[Label]:
    return list(await s.scalars(select(Label).order_by(Label.sort_order, Label.name)))


@router.post("", response_model=LabelOut, status_code=201)
async def create_label(body: LabelIn, s: AsyncSession = Depends(get_session)) -> Label:
    top = await s.scalar(select(func.max(Label.sort_order)))
    label = Label(name=_clean_name(body.name), color=body.color,
                  sort_order=0 if top is None else int(top) + 1)
    s.add(label)
    await s.commit()
    await s.refresh(label)
    return label


@router.patch("/{label_id}", response_model=LabelOut)
async def patch_label(
    label_id: uuid.UUID, body: LabelPatch, s: AsyncSession = Depends(get_session)
) -> Label:
    label = await _get_label(s, label_id)
    if body.name is not None:
        label.name = _clean_name(body.name)
    if body.color is not None:
        label.color = body.color
    if body.sort_order is not None:
        label.sort_order = body.sort_order
    await s.commit()
    await s.refresh(label)
    return label


@router.delete("/{label_id}", status_code=204)
async def delete_label(label_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    # card_labels уезжает каскадом — метка снимается со всех карточек разом.
    await s.delete(await _get_label(s, label_id))
    await s.commit()
