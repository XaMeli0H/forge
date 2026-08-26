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
    Board, BoardColumn, Card, CardAttachment, CardChecklist, CardComment, CardLabel,
    ChecklistItem, Goal, Label,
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


async def _checklist_counts(
    s: AsyncSession, card_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """{карточка: (сделано, всего)} по всем её чек-листам вместе."""
    if not card_ids:
        return {}
    rows = (await s.execute(
        select(CardChecklist.card_id,
               func.count(ChecklistItem.id),
               func.count(ChecklistItem.id).filter(ChecklistItem.done.is_(True)))
        .join(ChecklistItem, ChecklistItem.checklist_id == CardChecklist.id)
        .where(CardChecklist.card_id.in_(card_ids))
        .group_by(CardChecklist.card_id)
    )).all()
    return {r[0]: (int(r[2]), int(r[1])) for r in rows}


async def _served_goal_titles(s: AsyncSession, cards: list[Card]) -> dict[uuid.UUID, str]:
    """{цель: название} для целей, которым служат эти карточки.

    Нужно на плитке: связь «задача → цель» есть в данных, но без названия её
    на доске не видно вовсе.
    """
    ids = {c.goal_id for c in cards if c.goal_id}
    if not ids:
        return {}
    rows = (await s.execute(select(Goal.id, Goal.title).where(Goal.id.in_(ids)))).all()
    return {r[0]: r[1] for r in rows}


async def _goal_cards(
    s: AsyncSession, card_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[uuid.UUID, int]]:
    """{карточка-цель: (сама цель, процент эффективности)}. Пусто для задач.

    Цель отдаётся вместе с процентом, потому что доске нужно и то и другое:
    процент — на карточку, id цели — чтобы отбить её задачи отступом.

    Признак «это цель» — наличие строки goals с таким card_id, а не
    cards.goal_id: тот отвечает на обратный вопрос, какой цели карточка служит.
    """
    if not card_ids:
        return {}
    from app import goal_checklist
    from app.models import GoalChecklistItem

    goals = list(await s.scalars(select(Goal).where(Goal.card_id.in_(card_ids))))
    if not goals:
        return {}
    rows = await s.scalars(
        select(GoalChecklistItem).where(
            GoalChecklistItem.goal_id.in_([g.id for g in goals])))
    acknowledged: dict[uuid.UUID, set[str]] = {}
    for row in rows:
        if row.acknowledged_at is not None:
            acknowledged.setdefault(row.goal_id, set()).add(row.key)
    total = len(goal_checklist.KEYS)
    return {
        g.card_id: (
            g.id,
            round(goal_checklist.progress(g, acknowledged.get(g.id, set())) * 100 / total),
        )
        for g in goals
    }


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
    checklists = await _checklist_counts(s, card_ids)
    goal_pct = await _goal_cards(s, card_ids)
    served = await _served_goal_titles(s, cards)
    comments = await _count_by_card(s, CardComment, card_ids)
    attachments = await _count_by_card(s, CardAttachment, card_ids)

    by_column: dict[uuid.UUID, list[dict]] = {cid: [] for cid in column_ids}
    for c in cards:
        done, total = checklists.get(c.id, (0, 0))
        by_column[c.column_id].append({
            "id": c.id, "column_id": c.column_id, "title": c.title,
            "due_date": c.due_date, "start_date": c.start_date, "priority": c.priority,
            "done": c.done, "sort_order": c.sort_order,
            "repeats": bool(c.repeat_rule),
            "labels": labels.get(c.id, []),
            "checklist_done": done, "checklist_total": total,
            "comment_count": comments.get(c.id, 0),
            "attachment_count": attachments.get(c.id, 0),
            "goal_id": c.goal_id,
            "goal_title": served.get(c.goal_id) if c.goal_id else None,
            "is_goal": c.id in goal_pct,
            "own_goal_id": goal_pct[c.id][0] if c.id in goal_pct else None,
            "effectiveness_pct": goal_pct[c.id][1] if c.id in goal_pct else None,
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
    return {
        "id": b.id, "name": b.name,
        "sort_order": b.sort_order, "archived": b.archived_at is not None,
    }


async def search_cards(
    s: AsyncSession, *, q: str = "", board_id: uuid.UUID | None = None,
    goal_id: uuid.UUID | None = None, label_id: uuid.UUID | None = None,
    priority: str | None = None, due_before=None, done: bool | None = None,
    archived: bool = False,
) -> list[dict]:
    """Плоский список карточек по всем доскам.

    Сортировка — по сроку, ближайший первым; карточки без срока уходят в
    конец, а не вклиниваются в середину.
    """
    q_stmt = (
        select(Card, BoardColumn.name, Board.id, Board.name, Goal.id, Goal.title)
        .join(BoardColumn, BoardColumn.id == Card.column_id)
        .join(Board, Board.id == BoardColumn.board_id)
        .outerjoin(Goal, Goal.id == Card.goal_id)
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
        q_stmt = q_stmt.where(Card.goal_id == goal_id)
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
    checklists = await _checklist_counts(s, card_ids)
    goal_pct = await _goal_cards(s, card_ids)
    comments = await _count_by_card(s, CardComment, card_ids)
    attachments = await _count_by_card(s, CardAttachment, card_ids)

    out = []
    for card, column_name, b_id, b_name, g_id, g_title in rows:
        cl_done, cl_total = checklists.get(card.id, (0, 0))
        out.append({
            "id": card.id, "column_id": card.column_id, "title": card.title,
            "due_date": card.due_date, "start_date": card.start_date,
            "priority": card.priority, "done": card.done, "sort_order": card.sort_order,
            "repeats": bool(card.repeat_rule),
            "labels": labels.get(card.id, []),
            "checklist_done": cl_done, "checklist_total": cl_total,
            "goal_id": card.goal_id,
            "is_goal": card.id in goal_pct,
            "own_goal_id": goal_pct[card.id][0] if card.id in goal_pct else None,
            "effectiveness_pct": goal_pct[card.id][1] if card.id in goal_pct else None,
            "comment_count": comments.get(card.id, 0),
            "attachment_count": attachments.get(card.id, 0),
            "board_id": b_id, "board_name": b_name,
            "goal_id": g_id, "goal_title": g_title,
            "column_name": column_name,
            "archived": card.archived_at is not None,
        })
    return out


async def owning_column(s: AsyncSession, card: Card) -> BoardColumn | None:
    """Колонка карточки. Карточка всегда в колонке — подзадач больше нет."""
    return await s.get(BoardColumn, card.column_id)


async def card_out(s: AsyncSession, card: Card) -> dict:
    col = await owning_column(s, card)
    board = await s.get(Board, col.board_id) if col else None
    # Цель карточки: либо она сама ею является, либо служит ей.
    own_goal = await s.scalar(select(Goal).where(Goal.card_id == card.id))
    goal = own_goal or (await s.get(Goal, card.goal_id) if card.goal_id else None)
    labels = list(await s.scalars(
        select(Label).join(CardLabel, CardLabel.label_id == Label.id)
        .where(CardLabel.card_id == card.id).order_by(Label.sort_order, Label.name)))
    checklists = await card_checklists(s, card.id)
    comments = await s.scalar(
        select(func.count()).select_from(CardComment).where(CardComment.card_id == card.id))
    attachments = await s.scalar(
        select(func.count()).select_from(CardAttachment).where(CardAttachment.card_id == card.id))
    return {
        "id": card.id, "column_id": card.column_id,
        "board_id": board.id if board else None,
        "board_name": board.name if board else None,
        "goal_id": goal.id if goal else None,
        "goal_title": goal.title if goal else None,
        "title": card.title, "description": card.description, "priority": card.priority,
        "start_date": card.start_date, "due_date": card.due_date,
        "done": card.done, "done_at": card.done_at, "sort_order": card.sort_order,
        "repeat_rule": card.repeat_rule, "repeat_until": card.repeat_until,
        "archived": card.archived_at is not None,
        "labels": labels, "checklists": checklists,
        "goal_id": card.goal_id,
        "own_goal_id": own_goal.id if own_goal else None,
        "is_goal": own_goal is not None,
        "comment_count": int(comments or 0), "attachment_count": int(attachments or 0),
        "created_at": card.created_at, "updated_at": card.updated_at,
    }


async def card_checklists(s: AsyncSession, card_id: uuid.UUID) -> list[dict]:
    """Именованные чек-листы карточки с пунктами и своим счётом у каждого."""
    lists = list(await s.scalars(
        select(CardChecklist).where(CardChecklist.card_id == card_id)
        .order_by(CardChecklist.sort_order, CardChecklist.created_at)))
    if not lists:
        return []
    items = list(await s.scalars(
        select(ChecklistItem)
        .where(ChecklistItem.checklist_id.in_([c.id for c in lists]))
        .order_by(ChecklistItem.sort_order, ChecklistItem.id)))
    by_list: dict[uuid.UUID, list[ChecklistItem]] = {c.id: [] for c in lists}
    for item in items:
        by_list[item.checklist_id].append(item)
    return [{
        "id": c.id, "name": c.name, "sort_order": c.sort_order,
        "done": sum(1 for i in by_list[c.id] if i.done),
        "total": len(by_list[c.id]),
        "items": by_list[c.id],
    } for c in lists]
