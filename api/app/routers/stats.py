import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import stats as svc
from app.db import get_session
from app.models import Category

router = APIRouter(prefix="/stats", tags=["stats"])

_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _parse_month(month: str) -> tuple[int, int]:
    m = _MONTH_RE.match(month)
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise HTTPException(422, f"некорректный месяц: {month!r}")
    return int(m.group(1)), int(m.group(2))


@router.get("/categories")
async def categories(month: str, s: AsyncSession = Depends(get_session)) -> dict:
    year, mon = _parse_month(month)
    prev_year, prev_mon = (year - 1, 12) if mon == 1 else (year, mon - 1)

    cur = await svc.by_category(s, *svc.month_bounds(year, mon))
    prev = await svc.by_category(s, *svc.month_bounds(prev_year, prev_mon))

    # Категории из обоих месяцев: та, что была в прошлом и пропала в этом —
    # тоже новость, ради которой сюда и заходят.
    ids = {cid for cid in (cur.keys() | prev.keys()) if cid is not None}
    named = {c.id: c for c in await s.scalars(select(Category).where(Category.id.in_(ids)))} if ids else {}

    items = []
    for cid in cur.keys() | prev.keys():
        cat = named.get(cid) if cid else None
        items.append({
            "category_id": str(cid) if cid else None,
            "name": cat.name if cat else None,          # None — «Без категории»
            "icon": cat.icon if cat else "",
            "spent_base_minor": cur.get(cid, 0),
            "prev_spent_base_minor": prev.get(cid, 0),
        })
    items.sort(key=lambda i: i["spent_base_minor"])
    return {"month": month, "items": items}
