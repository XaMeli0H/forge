FULL = {"has_score": True, "long_horizon": True,
        "matches_values": True, "uses_top_talents": True}


def _goal(**over) -> dict:
    return {"title": "Подушка", "sphere": "Финансы",
            "year_vision": "полгода расходов на счету",
            "quarter_milestone": "3 000 € к декабрю", "week_target": "отложить 300 €",
            "filter": FULL} | over


async def test_goal_without_money_target_is_valid(client, session) -> None:
    """Цель «Тело» деньгами не меряется — target_minor не обязателен."""
    r = await client.post("/goals", json=_goal(title="Бег", sphere="Тело",
                                               year_vision="полумарафон"))
    assert r.status_code == 201
    assert r.json()["pct"] is None and r.json()["target_minor"] is None


async def test_year_vision_is_required(client, session) -> None:
    r = await client.post("/goals", json=_goal(year_vision=""))
    assert r.status_code == 422


async def test_failed_filter_is_rejected_with_reasons(client, session) -> None:
    r = await client.post("/goals", json=_goal(
        filter=FULL | {"has_score": False, "matches_values": False}))
    assert r.status_code == 400
    assert set(r.json()["detail"]["failed"]) == {"has_score", "matches_values"}


async def test_conscious_override_saves_and_marks(client, session) -> None:
    r = await client.post("/goals", json=_goal(
        filter=FULL | {"has_score": False, "override_conscious": True}))
    assert r.status_code == 201
    assert r.json()["out_of_filter"] is True


async def test_clean_goal_is_not_out_of_filter(client, session) -> None:
    assert (await client.post("/goals", json=_goal())).json()["out_of_filter"] is False


async def test_alt_paths_round_trip(client, session) -> None:
    r = await client.post("/goals", json=_goal(alt_paths=["копить", "подработка"]))
    assert r.json()["alt_paths"] == ["копить", "подработка"]


async def test_stale_flag_after_three_weeks(client, session, monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone

    from app.models import Goal
    from sqlalchemy import select

    await client.post("/goals", json=_goal())
    g = (await session.scalars(select(Goal))).one()
    g.last_progress_at = datetime.now(timezone.utc) - timedelta(days=22)
    await session.commit()

    assert (await client.get("/goals")).json()[0]["stale"] is True


async def test_fresh_goal_is_not_stale(client, session) -> None:
    await client.post("/goals", json=_goal())
    assert (await client.get("/goals")).json()[0]["stale"] is False


async def test_financial_goal_still_reports_progress(client, session) -> None:
    r = await client.post("/goals", json=_goal(target_minor=300000))
    assert r.status_code == 201 and r.json()["pct"] == 0
    assert r.json()["remaining_minor"] == 300000
