import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.db import get_session
from app.goals_calc import days_left, progress, remaining
from app.models import Account, Goal, Metric, Transaction
from app.schemas import GoalIn, GoalOut, GoalPatch

router = APIRouter(prefix="/goals", tags=["goals"])

_STATUSES = {"active", "done"}
# Обнулять можно только эти поля; для остальных null в PATCH означает
# «не трогать», иначе прилетел бы NOT NULL из БД.
_NULLABLE = {"due_date", "pocket_id", "target_minor", "metric_id"}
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


async def _check_metric(s: AsyncSession, metric_id: uuid.UUID) -> None:
    if not await s.get(Metric, metric_id):
        raise HTTPException(400, "метрика не найдена")


def _out(g: Goal, pockets: dict[uuid.UUID, tuple[str, int]], today: date) -> dict:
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
    }


async def _one(s: AsyncSession, g: Goal) -> dict:
    pockets = await _pocket_state(s, {g.pocket_id} if g.pocket_id else set())
    return _out(g, pockets, daytime.today())


@router.get("", response_model=list[GoalOut])
async def list_goals(s: AsyncSession = Depends(get_session)) -> list[dict]:
    goals = list(await s.scalars(
        select(Goal).order_by(Goal.status == "done", Goal.created_at.desc())
    ))
    pockets = await _pocket_state(s, {g.pocket_id for g in goals if g.pocket_id})
    today = daytime.today()
    return [_out(g, pockets, today) for g in goals]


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

    data = body.model_dump(exclude={"filter"})
    data["title"], data["year_vision"] = title, year_vision
    g = Goal(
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
    await s.commit()
    return await _one(s, g)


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
    await s.delete(g)
    await s.commit()
