from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime, streak
from app.db import get_session
from app.models import DailyVisit

router = APIRouter(prefix="/visits", tags=["visits"])


@router.post("/today")
async def visit_today(s: AsyncSession = Depends(get_session)) -> dict:
    today = daytime.today()
    # ON CONFLICT DO NOTHING: Пульт дёргает ручку при каждом открытии,
    # второй заход за день не должен падать на первичном ключе.
    await s.execute(insert(DailyVisit).values(date=today).on_conflict_do_nothing())
    await s.commit()
    dates = list(await s.scalars(select(DailyVisit.date)))
    return {"date": today.isoformat(),
            "streak_days": streak.current(dates, today),
            "record_days": streak.record(dates)}
