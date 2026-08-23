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
            "repeats": bool(c.repeat_rule),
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


async def search_cards(
    s: AsyncSession, *, q: str = "", board_id: uuid.UUID | None = None,
    goal_id: uuid.UUID | None = None, label_id: uuid.UUID | None = None,
    priority: str | None = None, due_before=None, done: bool | None = None,
    archived: bool = False,
) -> list[dict]:
    """Плоский список карточек по всем доскам.

    Подзадачи сюда не попадают: список задач, разбавленный их же внутренними
    пунктами, читать невозможно. Сортировка — по сроку, ближайший первым;
    карточки без срока уходят в конец, а не вклиниваются в середину.
    """
    q_stmt = (
        select(Card, BoardColumn.name, Board.id, Board.name, Goal.id, Goal.title)
        .join(BoardColumn, BoardColumn.id == Card.column_id)
        .join(Board, Board.id == BoardColumn.board_id)
        .outerjoin(Goal, Goal.id == Board.goal_id)
        .where(Card.parent_card_id.is_(None))
    )
    if archived:
        q_stmt = q_stmt.where(Card.archived_at.is_not(None))
    else:
        q_stmt = q_stmt.where(Card.archived_at.is_(None))
    if q:
        like = f"%{q}%"
        q_stmt = q_stmt.where(Card.title.ilike(like) | Card.description.ilike(like))
    if board_id is not None:
        q_stmt = q_stmt.where(Board.id == board_id)
    if goal_id is not None:
        q_stmt = q_stmt.where(Board.goal_id == goal_id)
    if priority is not None:
        q_stmt = q_stmt.where(Card.priority == priority)
    if due_before is not None:
        q_stmt = q_stmt.where(Card.due_date.is_not(None), Card.due_date < due_before)
    if done is not None:
        q_stmt = q_stmt.where(Card.done.is_(done))
    if label_id is not None:
        q_stmt = q_stmt.where(
            Card.id.in_(select(CardLabel.card_id).where(CardLabel.label_id == label_id)))
    # nulls_last: у Postgres по возрастанию NULL идут последними и так, но
    # полагаться на умолчание в запросе, который читают глазами, не стоит.
    q_stmt = q_stmt.order_by(Card.due_date.asc().nulls_last(), Card.title)

    rows = (await s.execute(q_stmt)).all()
    cards = [r[0] for r in rows]
    card_ids = [c.id for c in cards]
    labels = await _labels_by_card(s, card_ids)
    subtasks = await _subtasks_by_card(s, card_ids)
    comments = await _count_by_card(s, CardComment, card_ids)
    attachments = await _count_by_card(s, CardAttachment, card_ids)

    out = []
    for card, column_name, b_id, b_name, g_id, g_title in rows:
        sub_done, sub_total = subtasks.get(card.id, (0, 0))
        out.append({
            "id": card.id, "column_id": card.column_id, "title": card.title,
            "due_date": card.due_date, "start_date": card.start_date,
            "priority": card.priority, "done": card.done, "sort_order": card.sort_order,
            "repeats": bool(card.repeat_rule),
            "labels": labels.get(card.id, []),
            "subtask_done": sub_done, "subtask_total": sub_total,
            "comment_count": comments.get(card.id, 0),
            "attachment_count": attachments.get(card.id, 0),
            "board_id": b_id, "board_name": b_name,
            "goal_id": g_id, "goal_title": g_title,
            "column_name": column_name,
            "archived": card.archived_at is not None,
        })
    return out


async def owning_column(s: AsyncSession, card: Card) -> BoardColumn | None:
    """Колонка карточки; для подзадачи — колонка её родителя."""
    if card.column_id is not None:
        return await s.get(BoardColumn, card.column_id)
    parent = await s.get(Card, card.parent_card_id)
    return await s.get(BoardColumn, parent.column_id) if parent and parent.column_id else None


async def card_out(s: AsyncSession, card: Card) -> dict:
    col = await owning_column(s, card)
    board = await s.get(Board, col.board_id) if col else None
    goal = await s.get(Goal, board.goal_id) if board and board.goal_id else None
    labels = list(await s.scalars(
        select(Label).join(CardLabel, CardLabel.label_id == Label.id)
        .where(CardLabel.card_id == card.id).order_by(Label.sort_order, Label.name)))
    subtasks = list(await s.scalars(
        select(Card).where(Card.parent_card_id == card.id, Card.archived_at.is_(None))
        .order_by(Card.sort_order, Card.created_at)))
    comments = await s.scalar(
        select(func.count()).select_from(CardComment).where(CardComment.card_id == card.id))
    attachments = await s.scalar(
        select(func.count()).select_from(CardAttachment).where(CardAttachment.card_id == card.id))
    return {
        "id": card.id, "column_id": card.column_id, "parent_card_id": card.parent_card_id,
        "board_id": board.id if board else None,
        "board_name": board.name if board else None,
        "goal_id": goal.id if goal else None,
        "goal_title": goal.title if goal else None,
        "title": card.title, "description": card.description, "priority": card.priority,
        "start_date": card.start_date, "due_date": card.due_date,
        "done": card.done, "done_at": card.done_at, "sort_order": card.sort_order,
        "repeat_rule": card.repeat_rule, "repeat_until": card.repeat_until,
        "archived": card.archived_at is not None,
        "labels": labels, "subtasks": subtasks,
        "comment_count": int(comments or 0), "attachment_count": int(attachments or 0),
        "created_at": card.created_at, "updated_at": card.updated_at,
    }
