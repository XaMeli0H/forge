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
from app.board_group import group_under_goals
from app.board_order import move_across, move_within
from app.models import (
    Board, BoardColumn, Card, CardAttachment, CardChecklist, CardLabel, ChecklistItem,
    Goal,
)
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


async def regroup_column(s: AsyncSession, column_id: uuid.UUID) -> None:
    """Поставить задачи цели сразу под её карточкой (см. app/board_group.py).

    Вызывается после каждой правки состава колонки: порядок хранения и порядок
    показа должны совпадать, иначе индекс из перетаскивания укажет не на ту
    карточку.
    """
    order = await column_card_ids(s, column_id)
    if not order:
        return
    cards = list(await s.scalars(select(Card).where(Card.id.in_(order))))
    serves = {c.id: c.goal_id for c in cards if c.goal_id}
    goals = list(await s.scalars(select(Goal).where(Goal.card_id.in_(order))))
    await _renumber(s, group_under_goals(order, serves, {g.id: g.card_id for g in goals}))


async def next_sort_order(s: AsyncSession, *, column_id: uuid.UUID) -> int:
    top = await s.scalar(
        select(func.max(Card.sort_order)).where(Card.column_id == column_id))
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

    Копируются заголовок, описание, приоритет, метки и чек-листы — пункты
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
    lists = list(await s.scalars(
        select(CardChecklist).where(CardChecklist.card_id == card.id)
        .order_by(CardChecklist.sort_order)))
    for i, old in enumerate(lists):
        copy = CardChecklist(card_id=fresh.id, name=old.name, sort_order=i)
        s.add(copy)
        await s.flush()
        items = await s.scalars(
            select(ChecklistItem).where(ChecklistItem.checklist_id == old.id)
            .order_by(ChecklistItem.sort_order))
        for j, item in enumerate(items):
            s.add(ChecklistItem(checklist_id=copy.id, text=item.text, sort_order=j))
    await card_events.log(s, fresh.id, card_events.CREATED, column=column.name)
    return fresh


async def sync_item_with_card(s: AsyncSession, card: Card) -> None:
    """Отметка пункта вслед за карточкой, которую он породил."""
    item = await s.scalar(
        select(ChecklistItem).where(ChecklistItem.generated_card_id == card.id))
    if item is None or item.done == card.done:
        return
    item.done = card.done
    item.done_at = daytime.now() if card.done else None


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
        await regroup_column(s, src.id)
        affected = [src]
    else:
        src_ids, dst_ids = move_across(
            await column_card_ids(s, src.id), await column_card_ids(s, to_column.id),
            card.id, to_index)
        card.column_id = to_column.id
        await _renumber(s, src_ids)
        await _renumber(s, dst_ids)
        await regroup_column(s, src.id)
        await regroup_column(s, to_column.id)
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
        # Пункт чек-листа, породивший карточку, идёт за ней следом.
        await sync_item_with_card(s, card)
        # Повтор порождается только при закрытии: возврат карточки из
        # «Готово» — это отмена, а не ещё одно выполнение.
        if to_column.is_done and card.repeat_rule:
            await spawn_repeat(s, card, src)

    await s.commit()
    return affected


async def card_ids_of_column(s: AsyncSession, column_id: uuid.UUID) -> list[uuid.UUID]:
    return list(await s.scalars(select(Card.id).where(Card.column_id == column_id)))


async def card_ids_of_board(s: AsyncSession, board_id: uuid.UUID) -> list[uuid.UUID]:
    return list(await s.scalars(
        select(Card.id).join(BoardColumn, BoardColumn.id == Card.column_id)
        .where(BoardColumn.board_id == board_id)))


async def card_ids_of_card(s: AsyncSession, card_id: uuid.UUID) -> list[uuid.UUID]:
    return [card_id]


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


async def card_ids_of_column(s: AsyncSession, column_id: uuid.UUID) -> list[uuid.UUID]:
    return list(await s.scalars(select(Card.id).where(Card.column_id == column_id)))


async def card_ids_of_board(s: AsyncSession, board_id: uuid.UUID) -> list[uuid.UUID]:
    return list(await s.scalars(
        select(Card.id).join(BoardColumn, BoardColumn.id == Card.column_id)
        .where(BoardColumn.board_id == board_id)))


async def card_ids_of_card(s: AsyncSession, card_id: uuid.UUID) -> list[uuid.UUID]:
    return [card_id]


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


async def _working_column(s: AsyncSession, board_id: uuid.UUID) -> BoardColumn | None:
    return await s.scalar(
        select(BoardColumn)
        .where(BoardColumn.board_id == board_id, BoardColumn.archived_at.is_(None),
               BoardColumn.is_done.is_(False))
        .order_by(BoardColumn.sort_order))


async def card_from_item(s: AsyncSession, item: ChecklistItem, parent: Card) -> Card:
    """Карточка из пункта чек-листа.

    Ложится в первую рабочую колонку той же доски: пункт — это работа, а не
    результат, и рождаться сразу в «Готово» он не должен.

    Наследует цель родителя: если родитель сам цель — служит ей, иначе служит
    той же цели, что и он. Так цепочка «задача → цель» не теряется.
    """
    column = await s.get(BoardColumn, parent.column_id)
    target = await _working_column(s, column.board_id) or column
    own_goal = await s.scalar(select(Goal).where(Goal.card_id == parent.id))
    card = Card(column_id=target.id, title=item.text,
                goal_id=own_goal.id if own_goal else parent.goal_id,
                sort_order=await next_sort_order(s, column_id=target.id))
    s.add(card)
    await s.flush()
    item.generated_card_id = card.id
    await card_events.log(s, card.id, card_events.CREATED, column=target.name)
    # Задача рождается в конце колонки, а место ей — под своей целью.
    await regroup_column(s, target.id)
    await s.commit()
    await s.refresh(card)
    return card


async def sync_card_with_item(s: AsyncSession, item: ChecklistItem) -> None:
    """Карточка вслед за пунктом: отметил пункт — задача уехала в «Готово».

    Идёт через move_card, чтобы «выполнено» по-прежнему задавала колонка, а не
    второй независимый флаг.
    """
    if item.generated_card_id is None:
        return
    card = await s.get(Card, item.generated_card_id)
    if card is None or card.done == item.done:
        return
    column = await s.get(BoardColumn, card.column_id)
    target = (await done_column(s, column.board_id) if item.done
              else await first_open_column(s, column.board_id))
    if target is None or target.id == card.column_id:
        card.done = item.done
        card.done_at = daytime.now() if item.done else None
        return
    await move_card(s, card, target, len(await column_card_ids(s, target.id)))
