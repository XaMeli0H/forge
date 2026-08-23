"""Операции над карточкой, которые нужны больше чем одному роутеру.

Перемещение живёт здесь, а не в routers/cards.py, потому что им пользуются
трое: сам перенос, кнопки «Сделано»/«Вернуть в работу» и — позже — «Ход дня»
на Пульте. Держать три копии перенумерации значит гарантированно получить три
разных поведения.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import card_events, daytime
from app.board_order import move_across, move_within
from app.models import BoardColumn, Card


async def column_card_ids(s: AsyncSession, column_id: uuid.UUID) -> list[uuid.UUID]:
    """Неархивные карточки колонки по порядку. Архивные из нумерации выпадают —
    их всё равно не видно, а возвращение из архива просто ставит карточку в
    конец."""
    return list(await s.scalars(
        select(Card.id)
        .where(Card.column_id == column_id, Card.archived_at.is_(None))
        .order_by(Card.sort_order, Card.created_at)
    ))


async def _renumber(s: AsyncSession, order: list[uuid.UUID]) -> None:
    cards = {c.id: c for c in await s.scalars(select(Card).where(Card.id.in_(order)))} if order else {}
    for i, cid in enumerate(order):
        cards[cid].sort_order = i


async def next_sort_order(s: AsyncSession, *, column_id: uuid.UUID | None = None,
                          parent_card_id: uuid.UUID | None = None) -> int:
    where = (Card.column_id == column_id) if column_id else (Card.parent_card_id == parent_card_id)
    top = await s.scalar(select(func.max(Card.sort_order)).where(where))
    return 0 if top is None else int(top) + 1


async def done_column(s: AsyncSession, board_id: uuid.UUID) -> BoardColumn | None:
    return await s.scalar(
        select(BoardColumn)
        .where(BoardColumn.board_id == board_id, BoardColumn.archived_at.is_(None),
               BoardColumn.is_done.is_(True))
        .order_by(BoardColumn.sort_order)
    )


async def first_open_column(s: AsyncSession, board_id: uuid.UUID) -> BoardColumn | None:
    return await s.scalar(
        select(BoardColumn)
        .where(BoardColumn.board_id == board_id, BoardColumn.archived_at.is_(None),
               BoardColumn.is_done.is_(False))
        .order_by(BoardColumn.sort_order)
    )


async def move_card(s: AsyncSession, card: Card, to_column: BoardColumn,
                    to_index: int) -> list[BoardColumn]:
    """Перенести карточку и перенумеровать затронутые колонки.

    Возвращает колонки, которые изменились, — ответ отдаёт их целиком, чтобы
    фронту не пришлось достраивать состояние догадками.

    Признак «выполнено» синхронизируется только когда is_done исходной и
    целевой колонок различаются: карточку, отмеченную руками, обычный перенос
    между двумя рабочими колонками не должен «размечать» обратно.
    """
    src = await s.get(BoardColumn, card.column_id)
    if src.id == to_column.id:
        await _renumber(s, move_within(await column_card_ids(s, src.id), card.id, to_index))
        affected = [src]
    else:
        src_ids, dst_ids = move_across(
            await column_card_ids(s, src.id), await column_card_ids(s, to_column.id),
            card.id, to_index)
        card.column_id = to_column.id
        await _renumber(s, src_ids)
        await _renumber(s, dst_ids)
        affected = [src, to_column]
        # Перестановку внутри колонки не пишем: журнал забился бы шумом от
        # каждого подтягивания карточки вверх.
        await card_events.log(s, card.id, card_events.MOVED,
                              **{"from": src.name, "to": to_column.name})

    if src.is_done != to_column.is_done:
        card.done = to_column.is_done
        card.done_at = daytime.now() if to_column.is_done else None
        await card_events.log(
            s, card.id, card_events.DONE if to_column.is_done else card_events.UNDONE)

    await s.commit()
    return affected
