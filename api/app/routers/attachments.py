import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import storage
from app.config import settings
from app.db import get_session
from app.models import Card, CardAttachment
from app.schemas import AttachmentOut

router = APIRouter(tags=["attachments"])


@router.get("/cards/{card_id}/attachments", response_model=list[AttachmentOut])
async def list_attachments(
    card_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> list[CardAttachment]:
    if not await s.get(Card, card_id):
        raise HTTPException(404, "карточка не найдена")
    return list(await s.scalars(
        select(CardAttachment).where(CardAttachment.card_id == card_id)
        .order_by(CardAttachment.created_at)))


@router.post("/cards/{card_id}/attachments", response_model=AttachmentOut, status_code=201)
async def upload(
    card_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)
) -> CardAttachment:
    card = await s.get(Card, card_id)
    if not card:
        raise HTTPException(404, "карточка не найдена")

    data = await file.read()
    if not data:
        raise HTTPException(400, "файл пустой")
    if len(data) > settings.attachment_max_bytes:
        limit_mb = settings.attachment_max_bytes // (1024 * 1024)
        raise HTTPException(413, f"файл больше {limit_mb} МБ")

    name = storage.display_name(file.filename or "файл")
    key = storage.storage_key(card.id, name)
    storage.write(key, data)
    attachment = CardAttachment(
        card_id=card.id, filename=name, mime=file.content_type or "",
        size_bytes=len(data), storage_key=key)
    s.add(attachment)
    await s.commit()
    await s.refresh(attachment)
    return attachment


@router.get("/attachments/{attachment_id}")
async def download(attachment_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> Response:
    attachment = await s.get(CardAttachment, attachment_id)
    if not attachment:
        raise HTTPException(404, "вложение не найдено")
    path = storage.full_path(attachment.storage_key)
    if not path.is_file():
        raise HTTPException(404, "файл вложения не найден на диске")

    # Инлайн — только картинки из белого списка, и решает расширение, а не
    # присланный клиентом mime: .svg с заголовком image/png остаётся
    # исполняемым документом и, открытый на том же домене, крадёт сессию.
    inline = storage.is_inline(attachment.filename)
    disposition = "inline" if inline else "attachment"
    return Response(
        content=path.read_bytes(),
        media_type=attachment.mime if inline else "application/octet-stream",
        headers={
            # filename* с UTF-8 — иначе кириллица в имени превращается в кашу.
            "Content-Disposition":
                f"{disposition}; filename*=UTF-8''{_quote(attachment.filename)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/attachments/{attachment_id}", status_code=204)
async def delete_attachment(
    attachment_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> None:
    attachment = await s.get(CardAttachment, attachment_id)
    if not attachment:
        raise HTTPException(404, "вложение не найдено")
    storage.remove(attachment.storage_key)
    await s.delete(attachment)
    await s.commit()


def _quote(name: str) -> str:
    from urllib.parse import quote
    return quote(name, safe="")
