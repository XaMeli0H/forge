import uuid

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import card_events, daytime
from app.board_view import column_outs, search_cards
from app.card_ops import (
    card_ids_of_card, done_column, first_open_column, move_card, next_sort_order,
    purge_attachments, spawn_repeat,
)
from app.db import get_session
from app.models import (
    Board, BoardColumn, Card, CardAttachment, CardComment, CardEvent, CardLabel, Goal, Label,
)
from app.schemas import (
    CardActivityOut, CardIn, CardMoveIn, CardOut, CardPatch, CardSearchOut, ColumnOut,
    CommentIn, CommentOut, CommentPatch,
)

router = APIRouter(tags=["cards"])

PRIORITIES = ("none", "low", "med", "high")


async def _get_card(s: AsyncSession, card_id: uuid.UUID) -> Card:
    c = await s.get(Card, card_id)
    if not c:
        raise HTTPException(404, "карточка не найдена")
    return c


async def _get_column_or_400(s: AsyncSession, column_id: uuid.UUID) -> BoardColumn:
    col = await s.get(BoardColumn, column_id)
    if not col:
        raise HTTPException(400, "колонка не найдена")
    return col


def _clean_title(raw: str) -> str:
    title = raw.strip()
    if not title:
        raise HTTPException(400, "название карточки не может быть пустым")
    return title


def _check_priority(value: str) -> str:
    if value not in PRIORITIES:
        raise HTTPException(400, "недопустимый приоритет")
    return value


async def _owning_column(s: AsyncSession, card: Card) -> BoardColumn | None:
    """Колонка карточки; для подзадачи — колонка её родителя."""
    if card.column_id is not None:
        return await s.get(BoardColumn, card.column_id)
    parent = await s.get(Card, card.parent_card_id)
    return await s.get(BoardColumn, parent.column_id) if parent and parent.column_id else None


async def _card_out(s: AsyncSession, card: Card) -> dict:
    col = await _owning_column(s, card)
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


@router.post("/cards", response_model=CardOut, status_code=201)
async def create_card(body: CardIn, s: AsyncSession = Depends(get_session)) -> dict:
    if (body.column_id is None) == (body.parent_card_id is None):
        raise HTTPException(400, "карточка должна стоять в колонке либо быть подзадачей")
    title = _clean_title(body.title)
    _check_priority(body.priority)

    done = False
    if body.column_id is not None:
        col = await _get_column_or_400(s, body.column_id)
        order = await next_sort_order(s, column_id=body.column_id)
        # Карточка, заведённая прямо в «Готово», выполнена: признак задаёт
        # колонка, и заводить её невыполненной значило бы сразу разойтись.
        done = col.is_done
    else:
        parent = await s.get(Card, body.parent_card_id)
        if not parent:
            raise HTTPException(400, "родительская карточка не найдена")
        # Ровно один уровень вложенности: дерево произвольной глубины в личном
        # планировщике только запутывает, а доске нечем его показать.
        if parent.parent_card_id is not None:
            raise HTTPException(400, "у подзадачи не может быть своих подзадач")
        order = await next_sort_order(s, parent_card_id=body.parent_card_id)

    c = Card(column_id=body.column_id, parent_card_id=body.parent_card_id, title=title,
             description=body.description, priority=body.priority,
             start_date=body.start_date, due_date=body.due_date, sort_order=order,
             repeat_rule=body.repeat_rule, repeat_until=body.repeat_until,
             done=done, done_at=daytime.now() if done else None)
    s.add(c)
    await s.flush()
    await card_events.log(s, c.id, card_events.CREATED,
                          column=col.name if body.column_id is not None else None)
    await s.commit()
    await s.refresh(c)
    return await _card_out(s, c)


@router.get("/cards", response_model=list[CardSearchOut])
async def find_cards(
    q: str = "",
    board_id: uuid.UUID | None = None,
    goal_id: uuid.UUID | None = None,
    label_id: uuid.UUID | None = None,
    priority: str | None = None,
    due_before: date | None = None,
    done: bool | None = None,
    archived: bool = False,
    s: AsyncSession = Depends(get_session),
) -> list[dict]:
    """Плоский список карточек по всем доскам — питает виды «Список»,
    «Все задачи» и «Календарь»."""
    if priority is not None:
        _check_priority(priority)
    return await search_cards(
        s, q=q.strip(), board_id=board_id, goal_id=goal_id, label_id=label_id,
        priority=priority, due_before=due_before, done=done, archived=archived)


@router.get("/cards/{card_id}", response_model=CardOut)
async def get_card(card_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    return await _card_out(s, await _get_card(s, card_id))


@router.patch("/cards/{card_id}", response_model=CardOut)
async def patch_card(
    card_id: uuid.UUID, body: CardPatch, s: AsyncSession = Depends(get_session)
) -> dict:
    c = await _get_card(s, card_id)
    sent = body.model_fields_set
    # Пишем в журнал только то, что действительно изменилось: сохранение
    # формы без единой правки не должно оставлять след, иначе журнал
    # перестаёт что-либо значить.
    if "title" in sent and body.title is not None:
        title = _clean_title(body.title)
        if title != c.title:
            await card_events.log(s, c.id, card_events.RENAMED,
                                  **{"from": c.title, "to": title})
        c.title = title
    if "description" in sent and body.description is not None:
        c.description = body.description
    if "priority" in sent and body.priority is not None:
        priority = _check_priority(body.priority)
        if priority != c.priority:
            await card_events.log(s, c.id, card_events.PRIORITY_CHANGED,
                                  **{"from": c.priority, "to": priority})
        c.priority = priority
    if "due_date" in sent and body.due_date != c.due_date:
        await card_events.log(s, c.id, card_events.DUE_CHANGED,
                              **{"from": c.due_date, "to": body.due_date})
    # Даты и правило повтора обнуляемы: присланный null — это «убрать срок»,
    # а не «не трогать».
    for field in ("start_date", "due_date", "repeat_rule", "repeat_until"):
        if field in sent:
            setattr(c, field, getattr(body, field))
    if "archived" in sent and body.archived is not None:
        was_archived = c.archived_at is not None
        if was_archived != body.archived:
            await card_events.log(
                s, c.id,
                card_events.ARCHIVED if body.archived else card_events.UNARCHIVED)
        c.archived_at = daytime.now() if body.archived else None
    await s.commit()
    await s.refresh(c)
    return await _card_out(s, c)


@router.delete("/cards/{card_id}", status_code=204)
async def delete_card(card_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    card = await _get_card(s, card_id)
    # Файлы удаляем до карточки: после каскада узнать их ключи будет неоткуда.
    await purge_attachments(s, await card_ids_of_card(s, card.id))
    await s.delete(card)
    await s.commit()


@router.post("/cards/{card_id}/move", response_model=list[ColumnOut])
async def move(
    card_id: uuid.UUID, body: CardMoveIn, s: AsyncSession = Depends(get_session)
) -> list[dict]:
    c = await _get_card(s, card_id)
    if c.column_id is None:
        raise HTTPException(400, "подзадача не стоит в колонке — сначала сделай её карточкой")
    to_column = await _get_column_or_400(s, body.to_column_id)
    return await column_outs(s, await move_card(s, c, to_column, body.to_index))


@router.post("/cards/{card_id}/done", response_model=CardOut)
async def finish(card_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    c = await _get_card(s, card_id)
    col = await _owning_column(s, c)
    target = await done_column(s, col.board_id) if col and c.column_id is not None else None
    if target is not None and target.id != c.column_id:
        # Переносим, а не ставим галочку рядом: источник правды про
        # «выполнено» — колонка, иначе состояний становится два.
        await move_card(s, c, target, len(await _column_ids(s, target.id)))
    elif not c.done:
        c.done, c.done_at = True, daytime.now()
        await card_events.log(s, c.id, card_events.DONE)
        # На доске без is_done-колонки переносить некуда, но повтор всё равно
        # нужен: иначе повторяющаяся задача на такой доске закрылась бы
        # навсегда. У подзадачи повтора не бывает: она живёт внутри карточки,
        # и порождать из неё верхнеуровневую задачу в колонке родителя —
        # бессмыслица.
        if c.repeat_rule and col is not None and c.column_id is not None:
            await spawn_repeat(s, c, col)
        await s.commit()
    await s.refresh(c)
    return await _card_out(s, c)


@router.post("/cards/{card_id}/undone", response_model=CardOut)
async def unfinish(card_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    c = await _get_card(s, card_id)
    col = await _owning_column(s, c)
    target = await first_open_column(s, col.board_id) if col and c.column_id is not None else None
    if target is not None and col is not None and col.is_done and target.id != c.column_id:
        await move_card(s, c, target, len(await _column_ids(s, target.id)))
    elif c.done:
        c.done, c.done_at = False, None
        await card_events.log(s, c.id, card_events.UNDONE)
        await s.commit()
    await s.refresh(c)
    return await _card_out(s, c)


async def _column_ids(s: AsyncSession, column_id: uuid.UUID) -> list[uuid.UUID]:
    return list(await s.scalars(
        select(Card.id).where(Card.column_id == column_id, Card.archived_at.is_(None))))


@router.post("/cards/{card_id}/labels/{label_id}", response_model=CardOut)
async def attach_label(
    card_id: uuid.UUID, label_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> dict:
    c = await _get_card(s, card_id)
    label = await s.get(Label, label_id)
    if not label:
        raise HTTPException(404, "метка не найдена")
    # Повторный тап по метке на телефоне — обычное дело, поэтому идемпотентно.
    existing = await s.get(CardLabel, {"card_id": c.id, "label_id": label_id})
    if existing is None:
        s.add(CardLabel(card_id=c.id, label_id=label_id))
        await card_events.log(s, c.id, card_events.LABEL_ADDED, label=label.name)
        await s.commit()
    return await _card_out(s, c)


@router.delete("/cards/{card_id}/labels/{label_id}", response_model=CardOut)
async def detach_label(
    card_id: uuid.UUID, label_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> dict:
    c = await _get_card(s, card_id)
    link = await s.get(CardLabel, {"card_id": c.id, "label_id": label_id})
    if link is not None:
        label = await s.get(Label, label_id)
        await s.delete(link)
        await card_events.log(s, c.id, card_events.LABEL_REMOVED,
                              label=label.name if label else "")
        await s.commit()
    return await _card_out(s, c)


@router.get("/cards/{card_id}/activity", response_model=CardActivityOut)
async def card_activity(card_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    """Комментарии и журнал одним запросом: модалка всё равно показывает их
    рядом, а два запроса на открытие карточки — это две задержки подряд."""
    c = await _get_card(s, card_id)
    comments = list(await s.scalars(
        select(CardComment).where(CardComment.card_id == c.id)
        .order_by(CardComment.created_at)))
    events = list(await s.scalars(
        select(CardEvent).where(CardEvent.card_id == c.id)
        .order_by(CardEvent.created_at.desc(), CardEvent.id)))
    return {"comments": comments, "events": events}


@router.post("/cards/{card_id}/comments", response_model=CommentOut, status_code=201)
async def add_comment(
    card_id: uuid.UUID, body: CommentIn, s: AsyncSession = Depends(get_session)
) -> CardComment:
    c = await _get_card(s, card_id)
    text = body.body.strip()
    if not text:
        raise HTTPException(400, "комментарий не может быть пустым")
    comment = CardComment(card_id=c.id, body=text)
    s.add(comment)
    await card_events.log(s, c.id, card_events.COMMENT_ADDED)
    await s.commit()
    await s.refresh(comment)
    return comment


@router.patch("/comments/{comment_id}", response_model=CommentOut)
async def patch_comment(
    comment_id: uuid.UUID, body: CommentPatch, s: AsyncSession = Depends(get_session)
) -> CardComment:
    comment = await s.get(CardComment, comment_id)
    if not comment:
        raise HTTPException(404, "комментарий не найден")
    text = body.body.strip()
    if not text:
        raise HTTPException(400, "комментарий не может быть пустым")
    comment.body = text
    await s.commit()
    await s.refresh(comment)
    return comment


@router.delete("/comments/{comment_id}", status_code=204)
async def delete_comment(comment_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    comment = await s.get(CardComment, comment_id)
    if not comment:
        raise HTTPException(404, "комментарий не найден")
    await s.delete(comment)
    await s.commit()
