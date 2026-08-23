import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import metrics_service as svc
from app.db import get_session
from app.models import Metric
from app.schemas import MetricIn, MetricPatch

router = APIRouter(prefix="/metrics", tags=["metrics"])

# Numeric(18,4) в БД: 18 значащих цифр, 4 после точки — то есть до 18 цифр
# суммарно, иначе asyncpg роняет вставку NumericValueOutOfRangeError (500).
_METRIC_QUANT = Decimal("0.0001")
_METRIC_MAX_DIGITS = 18

DIRECTIONS = ("higher_wins", "lower_wins")
RIVAL_KINDS = ("target", "prev_period", "benchmark", "custom")
# Поля, которые у авто-метрики задаёт её расчёт: единицу и направление правкой
# не изменить, иначе карточка начнёт врать про то, что показывает.
_AUTO_LOCKED = ("unit", "direction")


def _to_decimal(raw: str) -> Decimal:
    """Строка PATCH → Decimal, безопасный для Numeric(18,4) и `is_green`.

    Три вещи, которые роняли `/metrics` целиком, если не ловить их здесь:
    NaN/Infinity — валидные Decimal, но `is_green` падает на сравнении их с
    обычным числом (InvalidOperation) на КАЖДОМ GET, не только у этой
    карточки; переполнение диапазона — asyncpg бросает необработанный 500 и
    ломает транзакцию; экспоненциальная запись ("1e2" → "1E+2") — квантуем
    сразу до масштаба колонки, чтобы в ответе не всплыла экспонента.
    """
    try:
        value = Decimal(raw)
    except InvalidOperation as e:
        raise HTTPException(422, f"не число: {raw!r}") from e
    if not value.is_finite():
        raise HTTPException(422, f"значение должно быть конечным числом: {raw!r}")
    try:
        value = value.quantize(_METRIC_QUANT)
    except InvalidOperation as e:
        raise HTTPException(422, f"значение не помещается в допустимый диапазон: {raw!r}") from e
    if len(value.as_tuple().digits) > _METRIC_MAX_DIGITS:
        raise HTTPException(422, f"значение не помещается в допустимый диапазон: {raw!r}")
    return value


def _check_choice(value: str, allowed: tuple[str, ...], what: str) -> str:
    if value not in allowed:
        raise HTTPException(400, f"недопустимое значение для {what}")
    return value


async def _one(s: AsyncSession, metric_id: uuid.UUID) -> dict:
    """Карточка метрики из общего табло: единый формат вывода для всех ответов."""
    board = await svc.board(s)
    found = next((x for x in board if x["id"] == str(metric_id)), None)
    if found is not None:
        return found
    # Скрытая метрика на табло не попадает, но ответить на PATCH чем-то надо.
    m = await s.get(Metric, metric_id)
    return {"id": str(m.id), "title": m.title, "unit": m.unit, "source": m.source,
            "auto_kind": m.auto_kind, "my_value": None, "rival_kind": m.rival_kind,
            "rival_label": m.rival_label, "rival_value": None,
            "direction": m.direction, "is_green": False, "hint": ""}


@router.get("")
async def list_metrics(s: AsyncSession = Depends(get_session)) -> list[dict]:
    return await svc.board(s)


@router.post("", status_code=201)
async def create_metric(body: MetricIn, s: AsyncSession = Depends(get_session)) -> dict:
    """Своя метрика — например «минуты в приложении за неделю».

    Только ручная: авто-метрики считаются из операций и заводятся сидом, их
    состав задаёт код.
    """
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "название метрики не может быть пустым")
    _check_choice(body.direction, DIRECTIONS, "направления")
    _check_choice(body.rival_kind, RIVAL_KINDS, "соперника")
    top = await s.scalar(select(func.max(Metric.sort_order)))
    m = Metric(
        title=title, unit=body.unit, source="manual",
        direction=body.direction, rival_kind=body.rival_kind,
        rival_label=body.rival_label,
        rival_value=_to_decimal(body.rival_value) if body.rival_value is not None else None,
        my_value=_to_decimal(body.my_value) if body.my_value is not None else None,
        sort_order=0 if top is None else int(top) + 1)
    s.add(m)
    await s.commit()
    await s.refresh(m)
    return await _one(s, m.id)


@router.patch("/{metric_id}")
async def patch_metric(metric_id: uuid.UUID, body: MetricPatch,
                       s: AsyncSession = Depends(get_session)) -> dict:
    m = await s.get(Metric, metric_id)
    if not m:
        raise HTTPException(404, "метрика не найдена")
    data = body.model_dump(exclude_unset=True)
    if m.source == "finance_auto" and "my_value" in data:
        raise HTTPException(400, "значение авто-метрики считается из операций")
    if m.source == "finance_auto" and m.rival_kind == "prev_period" and "rival_value" in data:
        # У авто-метрики с соперником «прошлый период» rival_value всё равно
        # всегда пересчитывается из операций (board() предпочитает вычисленное
        # значение) — сохранённое PATCH'ем просто исчезло бы молча, лучше
        # сказать об этом прямо. У ручных метрик с тем же rival_kind
        # вычисленного соперника нет (§6 ревью), там PATCH работает как обычно.
        raise HTTPException(
            400, "у метрики с соперником «прошлый период» значение считается автоматически")
    locked = [k for k in _AUTO_LOCKED if k in data and data[k] is not None]
    if m.source == "finance_auto" and locked:
        raise HTTPException(400, "у авто-метрики единицу и направление задаёт её расчёт")
    if "direction" in data and data["direction"] is not None:
        _check_choice(data["direction"], DIRECTIONS, "направления")
    for key in ("title", "rival_label", "unit", "direction"):
        if key in data and data[key] is not None:
            setattr(m, key, data[key])
    if data.get("is_active") is not None:
        m.is_active = data["is_active"]
    for key in ("my_value", "rival_value"):
        if key in data:
            setattr(m, key, _to_decimal(data[key]) if data[key] is not None else None)
    await s.commit()
    return await _one(s, metric_id)


@router.delete("/{metric_id}", status_code=204)
async def delete_metric(metric_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    m = await s.get(Metric, metric_id)
    if not m:
        raise HTTPException(404, "метрика не найдена")
    if m.source == "finance_auto":
        # Сид заведёт её обратно при следующем деплое — удаление было бы
        # иллюзией. Скрытие такую метрику убирает с табло насовсем.
        raise HTTPException(400, "авто-метрику нельзя удалить, её можно скрыть")
    # Цель переживёт удаление: goals.metric_id стоит с ON DELETE SET NULL.
    await s.delete(m)
    await s.commit()
