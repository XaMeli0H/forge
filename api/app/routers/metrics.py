import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import metrics_service as svc
from app.db import get_session
from app.models import Metric
from app.schemas import MetricPatch

router = APIRouter(prefix="/metrics", tags=["metrics"])

# Numeric(18,4) в БД: 18 значащих цифр, 4 после точки — то есть до 18 цифр
# суммарно, иначе asyncpg роняет вставку NumericValueOutOfRangeError (500).
_METRIC_QUANT = Decimal("0.0001")
_METRIC_MAX_DIGITS = 18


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


@router.get("")
async def list_metrics(s: AsyncSession = Depends(get_session)) -> list[dict]:
    return await svc.board(s)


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
    for key in ("title", "rival_label"):
        if key in data and data[key] is not None:
            setattr(m, key, data[key])
    for key in ("my_value", "rival_value"):
        if key in data:
            setattr(m, key, _to_decimal(data[key]) if data[key] is not None else None)
    await s.commit()
    board = await svc.board(s)
    return next(x for x in board if x["id"] == str(metric_id))
