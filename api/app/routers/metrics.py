import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import metrics_service as svc
from app.db import get_session
from app.models import Metric
from app.schemas import MetricPatch

router = APIRouter(prefix="/metrics", tags=["metrics"])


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
    for key in ("title", "rival_label"):
        if key in data and data[key] is not None:
            setattr(m, key, data[key])
    for key in ("my_value", "rival_value"):
        if key in data:
            try:
                setattr(m, key, Decimal(data[key]) if data[key] is not None else None)
            except InvalidOperation as e:
                raise HTTPException(422, f"не число: {data[key]!r}") from e
    await s.commit()
    board = await svc.board(s)
    return next(x for x in board if x["id"] == str(metric_id))
