from datetime import date, timedelta

from sqlalchemy import select

from app import daytime
from app.models import Goal

MISSING = "00000000-0000-0000-0000-000000000009"


async def _goal(client, **extra) -> dict:
    r = await client.post("/goals", json={"title": "Полумарафон",
                                          "year_vision": "пробежать 21 км", **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def _with_rule(client, rule: str = "weekly:mo") -> dict:
    g = await _goal(client)
    return (await client.patch(f"/goals/{g['id']}", json={"review_rule": rule})).json()


async def test_review_moves_the_date_forward_by_the_rule(client):
    g = await _with_rule(client, "weekly:mo")
    before = date.fromisoformat(g["review_next_on"])
    after = date.fromisoformat((await client.post(f"/goals/{g['id']}/review")).json()
                               ["review_next_on"])
    assert after > before
    assert after.weekday() == 0, "правило weekly:mo — значит понедельник"


async def test_review_updates_last_progress(client, session):
    """Сверка и есть движение: странно ругать «цель без движения 3 недели» ту,
    по которой только что свёрились."""
    g = await _with_rule(client)
    stale = daytime.now() - timedelta(days=40)
    goal = (await session.scalars(select(Goal))).one()
    goal.last_progress_at = stale
    await session.commit()
    await client.post(f"/goals/{g['id']}/review")
    assert (await client.get(f"/goals/{g['id']}")).json()["stale"] is False


async def test_overdue_review_moves_into_the_future(client, session):
    """Свернулись через месяц после срока — следующая сверка должна оказаться
    впереди, а не остаться в прошлом."""
    g = await _with_rule(client, "monthly:1")
    goal = (await session.scalars(select(Goal))).one()
    goal.review_next_on = daytime.today() - timedelta(days=60)
    await session.commit()
    after = (await client.post(f"/goals/{g['id']}/review")).json()
    assert date.fromisoformat(after["review_next_on"]) > daytime.today()
    assert after["review_due"] is False


async def test_review_due_is_true_on_the_day(client, session):
    g = await _with_rule(client)
    goal = (await session.scalars(select(Goal))).one()
    goal.review_next_on = daytime.today()
    await session.commit()
    assert (await client.get(f"/goals/{g['id']}")).json()["review_due"] is True


async def test_review_due_is_true_when_overdue(client, session):
    g = await _with_rule(client)
    goal = (await session.scalars(select(Goal))).one()
    goal.review_next_on = daytime.today() - timedelta(days=3)
    await session.commit()
    assert (await client.get(f"/goals/{g['id']}")).json()["review_due"] is True


async def test_review_without_a_rule_is_rejected(client):
    g = await _goal(client)
    r = await client.post(f"/goals/{g['id']}/review")
    assert r.status_code == 400 and "периодичность" in r.json()["detail"]


async def test_garbage_rule_does_not_crash(client, session):
    """Правило могли испортить через API — запрос обязан ответить внятно, а не
    упасть пятисоткой."""
    g = await _with_rule(client)
    goal = (await session.scalars(select(Goal))).one()
    goal.review_rule = "каждый вторник"
    await session.commit()
    r = await client.post(f"/goals/{g['id']}/review")
    assert r.status_code == 400


async def test_review_on_missing_goal_is_404(client):
    assert (await client.post(f"/goals/{MISSING}/review")).status_code == 404


async def test_rule_change_recomputes_the_date(client):
    g = await _with_rule(client, "weekly:mo")
    monthly = (await client.patch(f"/goals/{g['id']}",
                                  json={"review_rule": "monthly:15"})).json()
    assert date.fromisoformat(monthly["review_next_on"]).day == 15
