"""Сборка колонок с карточками и счётчиками.

Живёт отдельно от роутеров, потому что нужна двоим: экрану доски
(`GET /boards/{id}/full`) и ответу на перемещение карточки, который отдаёт обе
затронутые колонки целиком.

Все счётчики собираются пачкой на весь набор карточек — по запросу на вид
счётчика, а не по запросу на карточку. Доска на пять колонок иначе
превращается в десятки запросов.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Board, BoardColumn, Card, CardAttachment, CardComment, CardLabel, Goal, Label,
)


async def _labels_by_card(s: AsyncSession, card_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    if not card_ids:
        return {}
    rows = (await s.execute(
        select(CardLabel.card_id, Label.id, Label.name, Label.color)
        .join(Label, Label.id == CardLabel.label_id)
        .where(CardLabel.card_id.in_(card_ids))
        .order_by(Label.sort_order, Label.name)
    )).all()
    out: dict[uuid.UUID, list[dict]] = {}
    for card_id, label_id, name, color in rows:
        out.setdefault(card_id, []).append({"id": label_id, "name": name, "color": color})
    return out


async def _subtasks_by_card(
    s: AsyncSession, card_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """{родитель: (сделано, всего)}. Архивные подзадачи в счёт не идут."""
    if not card_ids:
        return {}
    rows = (await s.execute(
        select(Card.parent_card_id,
               func.count(Card.id),
               func.count(Card.id).filter(Card.done.is_(True)))
        .where(Card.parent_card_id.in_(card_ids), Card.archived_at.is_(None))
        .group_by(Card.parent_card_id)
    )).all()
    return {r[0]: (int(r[2]), int(r[1])) for r in rows}


async def _count_by_card(s: AsyncSession, model, card_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not card_ids:
        return {}
    rows = (await s.execute(
        select(model.card_id, func.count(model.id))
        .where(model.card_id.in_(card_ids))
        .group_by(model.card_id)
    )).all()
    return {r[0]: int(r[1]) for r in rows}


async def column_outs(s: AsyncSession, columns: list[BoardColumn]) -> list[dict]:
    """Колонки в порядке, в котором их передали, с карточками и счётчиками."""
    column_ids = [c.id for c in columns]
    cards: list[Card] = []
    if column_ids:
        cards = list(await s.scalars(
            select(Card)
            .where(Card.column_id.in_(column_ids), Card.archived_at.is_(None))
            .order_by(Card.sort_order, Card.created_at)
        ))
    card_ids = [c.id for c in cards]
    labels = await _labels_by_card(s, card_ids)
    subtasks = await _subtasks_by_card(s, card_ids)
    comments = await _count_by_card(s, CardComment, card_ids)
    attachments = await _count_by_card(s, CardAttachment, card_ids)

    by_column: dict[uuid.UUID, list[dict]] = {cid: [] for cid in column_ids}
    for c in cards:
        done, total = subtasks.get(c.id, (0, 0))
        by_column[c.column_id].append({
            "id": c.id, "column_id": c.column_id, "title": c.title,
            "due_date": c.due_date, "start_date": c.start_date, "priority": c.priority,
            "done": c.done, "sort_order": c.sort_order,
            "labels": labels.get(c.id, []),
            "subtask_done": done, "subtask_total": total,
            "comment_count": comments.get(c.id, 0),
            "attachment_count": attachments.get(c.id, 0),
        })

    out = []
    for col in columns:
        items = by_column.get(col.id, [])
        out.append({
            "id": col.id, "board_id": col.board_id, "name": col.name, "color": col.color,
            "sort_order": col.sort_order, "wip_limit": col.wip_limit, "is_done": col.is_done,
            "archived": col.archived_at is not None,
            "card_count": len(items),
            "over_limit": col.wip_limit is not None and len(items) > col.wip_limit,
            "cards": items,
        })
    return out


async def live_columns(s: AsyncSession, board_id: uuid.UUID) -> list[BoardColumn]:
    """Неархивные колонки доски по порядку."""
    return list(await s.scalars(
        select(BoardColumn)
        .where(BoardColumn.board_id == board_id, BoardColumn.archived_at.is_(None))
        .order_by(BoardColumn.sort_order)
    ))


async def board_out(s: AsyncSession, b: Board) -> dict:
    title = None
    if b.goal_id is not None:
        g = await s.get(Goal, b.goal_id)
        title = g.title if g else None
    return {
        "id": b.id, "goal_id": b.goal_id, "goal_title": title, "name": b.name,
        "sort_order": b.sort_order, "archived": b.archived_at is not None,
    }
