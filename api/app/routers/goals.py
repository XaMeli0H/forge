import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime, goal_checklist, goals_autoclose, recurrence
from app.db import get_session
from app.goals_calc import days_left, progress, remaining
from app.card_ops import DEFAULT_COLUMNS, next_sort_order
from app.inbox_migration import INBOX_NAME
from app.models import (
    Account, Board, BoardColumn, Card, Goal, GoalChecklistItem, Metric, Transaction,
)
from app.schemas import ChecklistPatch, GoalIn, GoalOut, GoalPatch

router = APIRouter(prefix="/goals", tags=["goals"])

_STATUSES = {"active", "done"}
# Обнулять можно только эти поля; для остальных null в PATCH означает
# «не трогать», иначе прилетел бы NOT NULL из БД.
_NULLABLE = {"due_date", "pocket_id", "target_minor", "metric_id",
             "start_date", "review_rule", "review_until"}
STALE_DAYS = 21
_FILTER_LABELS = {
    "has_score": "здесь нельзя вести счёт",
    "long_horizon": "это разовый тренд, а не 1–3 года",
    "matches_values": "это против твоих ценностей",
    "uses_top_talents": "здесь нужны твои слабые стороны",
}


async def _pocket_state(s: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, tuple[str, int]]:
    """Имя и баланс каждой привязанной копилки — одним запросом на весь список."""
    if not ids:
        return {}
    rows = (await s.execute(
        select(Account.id, Account.name, func.coalesce(func.sum(Transaction.amount_minor), 0))
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.id.in_(ids))
        .group_by(Account.id, Account.name)
    )).all()
    return {r[0]: (r[1], int(r[2])) for r in rows}


async def _check_pocket(s: AsyncSession, pocket_id: uuid.UUID) -> None:
    a = await s.get(Account, pocket_id)
    if not a or a.kind != "pocket":
        raise HTTPException(400, "копилка не найдена")


async def _card_for_goal(s: AsyncSession, column_id: uuid.UUID | None, title: str) -> Card:
    """Карточка, которой цель будет являться.

    Создаётся до цели: ссылки образуют цикл, и порядок вставки фиксирован.
    Без указанной колонки берём первую рабочую колонку первой доски — пока
    доска одна, выбор очевиден.
    """
    if column_id is not None:
        column = await s.get(BoardColumn, column_id)
        if column is None:
            raise HTTPException(400, "колонка не найдена")
    else:
        column = await s.scalar(
            select(BoardColumn).join(Board, Board.id == BoardColumn.board_id)
            .where(BoardColumn.archived_at.is_(None), BoardColumn.is_done.is_(False),
                   Board.archived_at.is_(None))
            .order_by(Board.sort_order, BoardColumn.sort_order))
        if column is None:
            # Досок нет вовсе — заводим стартовую вместо отказа: состояние,
            # в котором цель создать нельзя, приложению не нужно.
            column = await _bootstrap_board(s)
    card = Card(column_id=column.id, title=title,
                sort_order=await next_sort_order(s, column_id=column.id))
    s.add(card)
    await s.flush()
    return card


async def _bootstrap_board(s: AsyncSession) -> BoardColumn:
    """Первая доска на чистой базе, с обычным набором колонок."""
    board = Board(name=INBOX_NAME, sort_order=0)
    s.add(board)
    await s.flush()
    columns = [BoardColumn(board_id=board.id, name=name, sort_order=i, is_done=is_done)
               for i, (name, is_done) in enumerate(DEFAULT_COLUMNS)]
    s.add_all(columns)
    await s.flush()
    return columns[0]


async def _check_metric(s: AsyncSession, metric_id: uuid.UUID) -> None:
    if not await s.get(Metric, metric_id):
        raise HTTPException(400, "метрика не найдена")


async def _checklist_rows(s: AsyncSession, goal_ids: set[uuid.UUID]) -> dict:
    """{цель: {ключ: строка}} — одним запросом на весь список целей."""
    if not goal_ids:
        return {}
    rows = await s.scalars(
        select(GoalChecklistItem).where(GoalChecklistItem.goal_id.in_(goal_ids))
        # populate_existing: строки правятся сырым upsert'ом мимо ORM, и без
        # этого сессия вернула бы объект из карты идентичности — то есть
        # состояние до правки (expire_on_commit=False).
        .execution_options(populate_existing=True))
    out: dict = {}
    for row in rows:
        out.setdefault(row.goal_id, {})[row.key] = row
    return out


def _out(g: Goal, pockets: dict[uuid.UUID, tuple[str, int]], today: date,
         checklist: dict | None = None, metric_title: str | None = None) -> dict:
    # Привязанная копилка — источник правды по накопленному; saved_minor у такой
    # цели остаётся в БД, но наружу не показывается.
    name, saved = None, g.saved_minor
    if g.pocket_id is not None and g.pocket_id in pockets:
        name, saved = pockets[g.pocket_id]
    return {
        "id": g.id, "title": g.title, "target_minor": g.target_minor, "currency": g.currency,
        "due_date": g.due_date, "pocket_id": g.pocket_id, "pocket_name": name,
        "saved_minor": saved, "status": g.status, "note": g.note,
        "pct": progress(g.target_minor, saved),
        "remaining_minor": remaining(g.target_minor, saved),
        "days_left": days_left(g.due_date, today),
        "sphere": g.sphere, "year_vision": g.year_vision,
        "quarter_milestone": g.quarter_milestone, "week_target": g.week_target,
        "alt_paths": list(g.alt_paths or []),
        # "Вне фильтра" — это факт о самих ответах, а не о том, нажимали ли когда-то
        # override: если хоть один из четырёх "нет", цель вне фильтра, что бы ни
        # стояло в filter_override_conscious (в т.ч. после PATCH, который не
        # проходит гейт создания — здесь он и виден, честно, без отдельной проверки).
        "out_of_filter": not (g.filter_has_score and g.filter_long_horizon
                               and g.filter_matches_values and g.filter_uses_top_talents),
        "stale": bool(g.last_progress_at
                      and (today - g.last_progress_at.date()).days > STALE_DAYS),
        # Поштучно — форме редактирования нечем иначе заполнить тумблеры
        # фильтра при повторном открытии цели (см. GoalOut.filter_*).
        "filter_has_score": g.filter_has_score,
        "filter_long_horizon": g.filter_long_horizon,
        "filter_matches_values": g.filter_matches_values,
        "filter_uses_top_talents": g.filter_uses_top_talents,
        "filter_override_conscious": g.filter_override_conscious,
        "metric_id": g.metric_id, "metric_title": metric_title,
        **_checklist_out(g, checklist or {}, today),
    }


def _checklist_out(g: Goal, rows: dict, today: date) -> dict:
    """Все 17 пунктов, независимо от того, есть ли под них строки в базе:
    состав задаёт код, а не наличие записей.

    Наружу это «эффективность цели» — качество её заполнения. Семь пунктов
    отмечаются по полям и вручную не ставятся, поэтому процент остаётся
    измерением, а не самооценкой.
    """
    acknowledged = {key for key, row in rows.items() if row.acknowledged_at is not None}
    items = [
        {"key": key,
         "done": goal_checklist.item_done(g, key, acknowledged),
         "note": rows[key].note if key in rows else ""}
        for key in goal_checklist.KEYS
    ]
    done, total = sum(1 for i in items if i["done"]), len(goal_checklist.KEYS)
    return {
        "card_id": g.card_id,
        "start_date": g.start_date,
        "pinned": g.pinned,
        "review_rule": g.review_rule,
        "review_next_on": g.review_next_on,
        "review_until": g.review_until,
        "review_due": g.review_next_on is not None and g.review_next_on <= today,
        "effectiveness_done": done,
        "effectiveness_total": total,
        # Процент считает сервер: клиент округлял бы сам и однажды разошёлся.
        "effectiveness_pct": round(done * 100 / total),
        "effectiveness": items,
    }


async def _metric_titles(s: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Названия привязанных метрик — одним запросом на весь список целей."""
    if not ids:
        return {}
    rows = (await s.execute(select(Metric.id, Metric.title).where(Metric.id.in_(ids)))).all()
    return {r[0]: r[1] for r in rows}


async def _one(s: AsyncSession, g: Goal) -> dict:
    pockets = await _pocket_state(s, {g.pocket_id} if g.pocket_id else set())
    rows = (await _checklist_rows(s, {g.id})).get(g.id, {})
    titles = await _metric_titles(s, {g.metric_id} if g.metric_id else set())
    return _out(g, pockets, daytime.today(), rows, titles.get(g.metric_id))


@router.get("", response_model=list[GoalOut])
async def list_goals(s: AsyncSession = Depends(get_session)) -> list[dict]:
    goals = list(await s.scalars(
        select(Goal).order_by(Goal.status == "done", Goal.created_at.desc())
    ))
    pockets = await _pocket_state(s, {g.pocket_id for g in goals if g.pocket_id})
    rows = await _checklist_rows(s, {g.id for g in goals})
    titles = await _metric_titles(s, {g.metric_id for g in goals if g.metric_id})
    today = daytime.today()
    return [_out(g, pockets, today, rows.get(g.id, {}), titles.get(g.metric_id))
            for g in goals]


@router.post("", response_model=GoalOut, status_code=201)
async def create_goal(body: GoalIn, s: AsyncSession = Depends(get_session)) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "название цели не может быть пустым")
    # min_length=1 пропускает строку из одних пробелов — strip() ловит её отдельно,
    # как и для title.
    year_vision = body.year_vision.strip()
    if not year_vision:
        raise HTTPException(400, "год-видение цели не может быть пустым")
    if body.pocket_id is not None:
        await _check_pocket(s, body.pocket_id)
    if body.metric_id is not None:
        await _check_metric(s, body.metric_id)

    failed = body.filter.failed()
    if failed and not body.filter.override_conscious:
        raise HTTPException(400, {
            "message": "Эта цель провалила фильтр: "
                       + ", ".join(_FILTER_LABELS[f] for f in failed)
                       + ". Скорее всего, это чужая игра.",
            "failed": failed})

    card = await _card_for_goal(s, body.column_id, title)

    data = body.model_dump(exclude={"filter", "column_id"})
    data["title"], data["year_vision"] = title, year_vision
    g = Goal(
        card_id=card.id,
        **data,
        filter_has_score=body.filter.has_score,
        filter_long_horizon=body.filter.long_horizon,
        filter_matches_values=body.filter.matches_values,
        filter_uses_top_talents=body.filter.uses_top_talents,
        filter_override_conscious=body.filter.override_conscious,
        last_progress_at=daytime.now(),
    )
    s.add(g)
    await s.commit()
    await s.refresh(g)
    return await _one(s, g)


@router.patch("/{goal_id}", response_model=GoalOut)
async def patch_goal(goal_id: uuid.UUID, body: GoalPatch, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items()
            if v is not None or k in _NULLABLE}
    if "title" in data:
        data["title"] = data["title"].strip()
        if not data["title"]:
            raise HTTPException(400, "название цели не может быть пустым")
    if "year_vision" in data:
        data["year_vision"] = data["year_vision"].strip()
        if not data["year_vision"]:
            raise HTTPException(400, "год-видение цели не может быть пустым")
    if "status" in data and data["status"] not in _STATUSES:
        raise HTTPException(400, "недопустимый статус цели")
    if data.get("pocket_id") is not None:
        await _check_pocket(s, data["pocket_id"])
    if data.get("metric_id") is not None:
        await _check_metric(s, data["metric_id"])
    # У Goal нет колонки "filter" — фильтр 4 вопросов хранится четырьмя
    # плоскими filter_* полями. exclude_unset у pydantic v2 рекурсивен: в
    # goal_filter приезжают только присланные ключи, поэтому недостающие
    # берём из уже сохранённого состояния, а не из дефолтов GoalFilterIn —
    # иначе неприсланный ответ тихо перезаписался бы на "да" (или упал бы
    # с KeyError, если брать по индексу вслепую).
    goal_filter = data.pop("filter", None)
    if goal_filter is not None:
        data["filter_has_score"] = goal_filter.get("has_score", g.filter_has_score)
        data["filter_long_horizon"] = goal_filter.get("long_horizon", g.filter_long_horizon)
        data["filter_matches_values"] = goal_filter.get("matches_values", g.filter_matches_values)
        data["filter_uses_top_talents"] = goal_filter.get("uses_top_talents", g.filter_uses_top_talents)
        data["filter_override_conscious"] = goal_filter.get(
            "override_conscious", g.filter_override_conscious)
    for k, v in data.items():
        setattr(g, k, v)
    # И предел тоже: сняли «повторять до» — сверки обязаны вернуться, сдвинули
    # его в прошлое — исчезнуть. Пересчитывать только по смене правила значит
    # оставить дату от старого предела.
    if "review_rule" in data or "review_until" in data:
        _reset_review_date(g)
    # Сумму цели могли пересмотреть вниз до уже накопленного, а ручное
    # накопленное — просто дописать: и то и другое достигает цели без единой
    # операции по счёту.
    await goals_autoclose.close_funded(s)
    await s.commit()
    return await _one(s, g)


def _reset_review_date(g: Goal) -> None:
    """Дата ближайшей сверки при смене правила. Правило сняли — снимаем и дату,
    иначе на Пульте осталась бы висеть сверка, которую нечем повторить."""
    if not g.review_rule:
        g.review_next_on = None
        return
    today = daytime.today()
    g.review_next_on = _within_limit(g, recurrence.next_due(g.review_rule, None, today))


def _within_limit(g: Goal, due: date | None) -> date | None:
    """Дата сверки, если она укладывается в «повторять до». За пределом сверок
    больше нет — как у повторов карточки (card_ops.next_repeat)."""
    if due is not None and g.review_until is not None and due > g.review_until:
        return None
    return due


@router.post("/{goal_id}/done", response_model=GoalOut)
async def finish_goal(goal_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    g.status = "done"
    await s.commit()
    return await _one(s, g)


@router.delete("/{goal_id}", status_code=204)
async def delete_goal(goal_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    # Удаляем карточку — цель уедет за ней каскадом. Иначе на доске осталась
    # бы карточка-призрак с названием удалённой цели.
    card = await s.get(Card, g.card_id) if g.card_id else None
    await s.delete(card or g)
    await s.commit()


@router.get("/{goal_id}", response_model=GoalOut)
async def get_goal(goal_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    return await _one(s, g)


@router.patch("/{goal_id}/checklist/{key}", response_model=GoalOut)
async def patch_checklist(
    goal_id: uuid.UUID, key: str, body: ChecklistPatch,
    s: AsyncSession = Depends(get_session),
) -> dict:
    """Заполнить пункт проработки.

    Строка заводится лениво, при первом обращении: у новой цели их нет вовсе, и
    заводить семнадцать пустых записей на каждую цель незачем.
    """
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    if key not in goal_checklist.KEYS:
        raise HTTPException(400, "неизвестный пункт чек-листа")
    if body.acknowledged is not None and goal_checklist.is_auto(key):
        # Иначе прогресс превратился бы в самооценку: галочка «Дедлайн» стояла
        # бы при пустом сроке.
        raise HTTPException(400, "этот пункт отмечается автоматически, по полю цели")

    # Upsert, а не «прочитать и вставить»: заметка сохраняется по уходу
    # фокуса, а кнопка «Проработано» шлёт свой запрос почти одновременно —
    # оба видели «строки нет» и вставляли её, вторая вставка падала на
    # составном ключе. Найдено живым кликом, не тестом: в тестах сессия одна,
    # и такой гонки там не бывает.
    now = daytime.now()
    values: dict = {"goal_id": g.id, "key": key, "note": "",
                    "acknowledged_at": None, "updated_at": now}
    # Обновляем только присланные поля: заметка, долетевшая после
    # подтверждения, не должна снимать отметку.
    updates: dict = {"updated_at": now}
    if body.note is not None:
        values["note"] = updates["note"] = body.note
    if body.acknowledged is not None:
        ack = now if body.acknowledged else None
        values["acknowledged_at"] = updates["acknowledged_at"] = ack

    await s.execute(
        pg_insert(GoalChecklistItem).values(**values)
        .on_conflict_do_update(index_elements=["goal_id", "key"], set_=updates))
    await s.commit()
    return await _one(s, g)


@router.post("/{goal_id}/review", response_model=GoalOut)
async def do_review(goal_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    """Сверка сделана: сдвигаем дату вперёд по правилу.

    Заодно обновляем last_progress_at — сверка и есть движение, странно ругать
    за простой цель, по которой только что свёрились.
    """
    g = await s.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    if not g.review_rule:
        raise HTTPException(400, "у цели не задана периодичность сверок")
    today = daytime.today()
    nxt = recurrence.next_due(g.review_rule, g.review_next_on, today)
    if nxt is None:
        # Правило испортили руками или через API — не роняем запрос, а честно
        # говорим, что повторить сверку нечем.
        raise HTTPException(400, "не удалось разобрать периодичность сверок")
    # За пределом «повторять до» цикл закончился — это не ошибка, а норма:
    # 400 здесь означал бы, что последнюю сверку нельзя закрыть.
    g.review_next_on = _within_limit(g, nxt)
    g.last_progress_at = daytime.now()
    await s.commit()
    return await _one(s, g)
