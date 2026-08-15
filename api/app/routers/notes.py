import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Note
from app.schemas import NoteIn, NoteOut, NotePatch

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("", response_model=list[NoteOut])
async def list_notes(s: AsyncSession = Depends(get_session)) -> list[Note]:
    return list(await s.scalars(select(Note).order_by(Note.created_at.desc())))


@router.post("", response_model=NoteOut, status_code=201)
async def create_note(body: NoteIn, s: AsyncSession = Depends(get_session)) -> Note:
    title, text = body.title.strip(), body.body.strip()
    if not title and not text:
        raise HTTPException(400, "заметка не может быть пустой")
    n = Note(title=title, body=text)
    s.add(n)
    await s.commit()
    await s.refresh(n)
    return n


@router.patch("/{note_id}", response_model=NoteOut)
async def patch_note(note_id: uuid.UUID, body: NotePatch, s: AsyncSession = Depends(get_session)) -> Note:
    n = await s.get(Note, note_id)
    if not n:
        raise HTTPException(404, "заметка не найдена")
    data = body.model_dump(exclude_unset=True)
    title = data["title"].strip() if data.get("title") is not None else n.title
    text = data["body"].strip() if data.get("body") is not None else n.body
    if not title and not text:
        raise HTTPException(400, "заметка не может быть пустой")
    n.title, n.body = title, text
    await s.commit()
    await s.refresh(n)
    return n


@router.delete("/{note_id}", status_code=204)
async def delete_note(note_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    n = await s.get(Note, note_id)
    if not n:
        raise HTTPException(404, "заметка не найдена")
    await s.delete(n)
    await s.commit()
