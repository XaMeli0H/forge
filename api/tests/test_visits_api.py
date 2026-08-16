from datetime import date

from sqlalchemy import select

from app import daytime
from app.models import DailyVisit


def _freeze(monkeypatch, d: date) -> None:
    monkeypatch.setattr(daytime, "today", lambda: d)


async def test_first_visit_starts_streak(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    r = await client.post("/visits/today")
    assert r.status_code == 200
    assert r.json() == {"date": "2026-08-16", "streak_days": 1, "record_days": 1}


async def test_repeat_visit_same_day_is_idempotent(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    await client.post("/visits/today")
    r = await client.post("/visits/today")
    assert r.json()["streak_days"] == 1
    assert len(list(await session.scalars(select(DailyVisit)))) == 1


async def test_streak_grows_next_day(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 15))
    await client.post("/visits/today")
    _freeze(monkeypatch, date(2026, 8, 16))
    assert (await client.post("/visits/today")).json()["streak_days"] == 2


async def test_record_survives_broken_streak(client, session, monkeypatch) -> None:
    for d in (date(2026, 8, 1), date(2026, 8, 2), date(2026, 8, 3)):
        _freeze(monkeypatch, d)
        await client.post("/visits/today")
    _freeze(monkeypatch, date(2026, 8, 16))
    body = (await client.post("/visits/today")).json()
    assert body == {"date": "2026-08-16", "streak_days": 1, "record_days": 3}


async def test_day_is_counted_in_user_timezone(client, session, monkeypatch) -> None:
    """23:30 UTC 15 августа — это уже 16-е в Берлине, день должен смениться."""
    from datetime import datetime, timezone
    monkeypatch.setattr(daytime, "now",
                        lambda: datetime(2026, 8, 15, 23, 30, tzinfo=timezone.utc))
    r = await client.post("/visits/today")
    assert r.json()["date"] == "2026-08-16"
