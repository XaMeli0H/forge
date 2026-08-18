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


async def test_override_without_any_failure_is_not_out_of_filter(client, session) -> None:
    """out_of_filter — про сами ответы, а не про нажатую галочку override: цель,
    прошедшую фильтр целиком, override_conscious не портит."""
    r = await client.post("/goals", json=_goal(filter=FULL | {"override_conscious": True}))
    assert r.status_code == 201
    assert r.json()["out_of_filter"] is False


async def test_patch_can_flip_goal_out_of_filter(client, session) -> None:
    """PATCH не проходит гейт создания, но раз out_of_filter считается по факту
    хранимых ответов, а не по override-флагу, испорченная фильтром через PATCH
    цель честно помечается — отдельная проверка в PATCH не нужна."""
    gid = (await client.post("/goals", json=_goal())).json()["id"]

    r = await client.patch(f"/goals/{gid}", json={"filter": {"has_score": False}})

    assert r.status_code == 200
    assert r.json()["out_of_filter"] is True


async def test_patch_partial_filter_preserves_other_answers(client, session) -> None:
    """Раньше частичный filter в PATCH либо падал 500 (KeyError на отсутствующем
    ключе), либо — если бы дефолты подставлялись из GoalFilterIn — тихо превращал
    неприсланные "нет" в "да". Оба поведения неверны: неприсланный ответ должен
    остаться таким, каким был сохранён."""
    import uuid

    from app.models import Goal
    from sqlalchemy import select

    gid = (await client.post("/goals", json=_goal(
        filter=FULL | {"long_horizon": False, "override_conscious": True}))).json()["id"]

    r = await client.patch(f"/goals/{gid}", json={"filter": {"long_horizon": True}})

    assert r.status_code == 200
    assert r.json()["out_of_filter"] is False
    g = (await session.scalars(select(Goal).where(Goal.id == uuid.UUID(gid)))).one()
    assert g.filter_has_score is True and g.filter_matches_values is True
    assert g.filter_uses_top_talents is True and g.filter_long_horizon is True


async def test_patch_filter_without_override_conscious_key_does_not_500(client, session) -> None:
    """Полный набор из четырёх вопросов, но без override_conscious, раньше тоже
    падал KeyError — override_conscious должен браться из сохранённого значения."""
    gid = (await client.post("/goals", json=_goal())).json()["id"]

    r = await client.patch(f"/goals/{gid}", json={
        "filter": {"has_score": True, "long_horizon": True,
                   "matches_values": True, "uses_top_talents": False}})

    assert r.status_code == 200
    assert r.json()["out_of_filter"] is True


async def test_get_returns_actual_filter_answers(client, session) -> None:
    """Форма редактирования на фронте заполняет тумблеры этими полями —
    агрегата out_of_filter для этого недостаточно, нужны сами ответы."""
    gid = (await client.post("/goals", json=_goal(
        filter=FULL | {"has_score": False, "override_conscious": True}))).json()["id"]

    g = next(x for x in (await client.get("/goals")).json() if x["id"] == gid)

    assert g["filter_has_score"] is False
    assert g["filter_long_horizon"] is True
    assert g["filter_matches_values"] is True
    assert g["filter_uses_top_talents"] is True
    assert g["filter_override_conscious"] is True


async def test_create_goal_with_unknown_metric_is_rejected(client, session) -> None:
    bad = "00000000-0000-0000-0000-000000000000"
    r = await client.post("/goals", json=_goal(metric_id=bad))
    assert r.status_code == 400


async def test_patch_goal_with_unknown_metric_is_rejected(client, session) -> None:
    gid = (await client.post("/goals", json=_goal())).json()["id"]
    bad = "00000000-0000-0000-0000-000000000000"

    r = await client.patch(f"/goals/{gid}", json={"metric_id": bad})

    assert r.status_code == 400
