"""Операции над карточкой, которые нужны больше чем одному роутеру.

Перемещение живёт здесь, а не в routers/cards.py, потому что им пользуются
трое: сам перенос, кнопки «Сделано»/«Вернуть в работу» и — позже — «Ход дня»
на Пульте. Держать три копии перенумерации значит гарантированно получить три
разных поведения.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import card_events, daytime, storage
from app.board_order import move_across, move_within
from app.models import Board, BoardColumn, Card, CardAttachment, CardLabel
from app.recurrence import next_due

# Новая доска приезжает с колонками: пустая доска бесполезна, и первое, что
# пришлось бы сделать руками, — завести ровно эти три.
DEFAULT_COLUMNS = (("Надо", False), ("В работе", False), ("Готово", True))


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


async def spawn_repeat(s: AsyncSession, card: Card, column: BoardColumn) -> Card | None:
    """Породить следующий повтор закрытой карточки в исходной колонке.

    Копируются заголовок, описание, приоритет, метки и подзадачи —
    несделанными: это новое выполнение, а не продолжение старого.
    Комментарии, вложения и журнал не копируются: они принадлежат конкретному
    выполнению, и тащить их в каждую копию значит хоронить новое в старом.
    """
    today = daytime.today()
    due = next_due(card.repeat_rule, card.due_date, today)
    if due is None:
        return None
    if card.repeat_until is not None and due > card.repeat_until:
        return None

    fresh = Card(
        column_id=column.id, title=card.title, description=card.description,
        priority=card.priority, due_date=due, repeat_rule=card.repeat_rule,
        repeat_until=card.repeat_until,
        sort_order=await next_sort_order(s, column_id=column.id))
    # Дату начала сдвигаем на тот же промежуток, что и срок: «начать за три
    # дня до» должно оставаться «за три дня до» и в следующем повторе.
    if card.start_date is not None and card.due_date is not None:
        fresh.start_date = due - (card.due_date - card.start_date)
    s.add(fresh)
    await s.flush()

    for label_id in await s.scalars(
            select(CardLabel.label_id).where(CardLabel.card_id == card.id)):
        s.add(CardLabel(card_id=fresh.id, label_id=label_id))
    subtasks = list(await s.scalars(
        select(Card).where(Card.parent_card_id == card.id, Card.archived_at.is_(None))
        .order_by(Card.sort_order, Card.created_at)))
    for i, sub in enumerate(subtasks):
        s.add(Card(parent_card_id=fresh.id, title=sub.title, description=sub.description,
                   priority=sub.priority, sort_order=i))
    await card_events.log(s, fresh.id, card_events.CREATED, column=column.name)
    return fresh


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
        # Повтор порождается только при закрытии: возврат карточки из
        # «Готово» — это отмена, а не ещё одно выполнение.
        if to_column.is_done and card.repeat_rule:
            await spawn_repeat(s, card, src)

    await s.commit()
    return affected


async def _with_subtasks(s: AsyncSession, top_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    if not top_ids:
        return []
    subs = list(await s.scalars(select(Card.id).where(Card.parent_card_id.in_(top_ids))))
    return top_ids + subs


async def card_ids_of_column(s: AsyncSession, column_id: uuid.UUID) -> list[uuid.UUID]:
    return await _with_subtasks(s, list(await s.scalars(
        select(Card.id).where(Card.column_id == column_id))))


async def card_ids_of_board(s: AsyncSession, board_id: uuid.UUID) -> list[uuid.UUID]:
    return await _with_subtasks(s, list(await s.scalars(
        select(Card.id).join(BoardColumn, BoardColumn.id == Card.column_id)
        .where(BoardColumn.board_id == board_id))))


async def card_ids_of_card(s: AsyncSession, card_id: uuid.UUID) -> list[uuid.UUID]:
    return await _with_subtasks(s, [card_id])


async def purge_attachments(s: AsyncSession, card_ids: list[uuid.UUID]) -> None:
    """Удалить файлы вложений перечисленных карточек.

    Записи в card_attachments уедут каскадом вместе с карточкой, а файлы на
    диске — нет: без этой уборки удаление доски тихо оставляло бы гигабайты
    сирот, на которые уже никто никогда не сошлётся.
    """
    if not card_ids:
        return
    for key in await s.scalars(
            select(CardAttachment.storage_key).where(CardAttachment.card_id.in_(card_ids))):
        storage.remove(key)


async def _goal_board(s: AsyncSession, goal) -> Board:
    """Живая доска цели; нет ни одной — заводим с именем цели.

    Доска — способ посмотреть на задачи, а не то, о чём надо думать при
    добавлении. Поэтому её появление берём на себя, а не заставляем человека
    сначала догадаться завести доску, а потом искать в ней «+ Карточка».
    """
    board = await s.scalar(
        select(Board).where(Board.goal_id == goal.id, Board.archived_at.is_(None))
        .order_by(Board.sort_order, Board.created_at))
    if board is not None:
        return board
    top = await s.scalar(select(func.max(Board.sort_order)))
    board = Board(goal_id=goal.id, name=goal.title,
                  sort_order=0 if top is None else int(top) + 1)
    s.add(board)
    await s.flush()
    for i, (name, is_done) in enumerate(DEFAULT_COLUMNS):
        s.add(BoardColumn(board_id=board.id, name=name, sort_order=i, is_done=is_done))
    await s.flush()
    return board


async def _working_column(s: AsyncSession, board: Board) -> BoardColumn:
    """Первая рабочая колонка доски.

    Колонок может не остаться вовсе или остаться только «Готово» — новая
    задача не должна рождаться выполненной, поэтому в таком случае заводим
    рабочую колонку.
    """
    column = await s.scalar(
        select(BoardColumn)
        .where(BoardColumn.board_id == board.id, BoardColumn.archived_at.is_(None),
               BoardColumn.is_done.is_(False))
        .order_by(BoardColumn.sort_order))
    if column is not None:
        return column
    column = BoardColumn(board_id=board.id, name=DEFAULT_COLUMNS[0][0], sort_order=0)
    s.add(column)
    await s.flush()
    return column


async def create_goal_task(s: AsyncSession, goal, title: str) -> Card:
    """Завести задачу прямо в цели. Доска и колонка подбираются сами."""
    board = await _goal_board(s, goal)
    column = await _working_column(s, board)
    card = Card(column_id=column.id, title=title,
                sort_order=await next_sort_order(s, column_id=column.id))
    s.add(card)
    await s.flush()
    await card_events.log(s, card.id, card_events.CREATED, column=column.name)
    await s.commit()
    await s.refresh(card)
    return card
