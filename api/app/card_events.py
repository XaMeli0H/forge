"""Журнал активности карточки.

Пишем только то, что человек потом захочет вспомнить: переносы между
колонками, переименования, смену срока, метки, закрытие. Перестановку внутри
колонки не пишем — иначе журнал забьётся шумом от каждого подтягивания
карточки вверх и перестанет что-либо значить.

Событие не коммитит — коммит делает тот, кто изменил карточку, чтобы правка
и запись о ней попали в одну транзакцию.
"""
import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CardEvent

# Виды событий. Держим списком, чтобы опечатка в строке была заметна глазом
# при чтении, а не всплыла пустым журналом через месяц.
CREATED = "created"
MOVED = "moved"
RENAMED = "renamed"
DUE_CHANGED = "due_changed"
PRIORITY_CHANGED = "priority_changed"
DONE = "done"
UNDONE = "undone"
ARCHIVED = "archived"
UNARCHIVED = "unarchived"
LABEL_ADDED = "label_added"
LABEL_REMOVED = "label_removed"
COMMENT_ADDED = "comment_added"


def _plain(value: object) -> object:
    """Даты в JSONB кладём строками — иначе asyncpg не умеет их сериализовать."""
    return value.isoformat() if isinstance(value, date) else value


async def log(s: AsyncSession, card_id: uuid.UUID, kind: str, **payload: object) -> None:
    s.add(CardEvent(card_id=card_id, kind=kind,
                    payload={k: _plain(v) for k, v in payload.items()}))
