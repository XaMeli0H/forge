"""Создание, правка и удаление ручных метрик.

До этого метрики заводились только сидом: модель была, а завести свою —
например «минуты в приложении за неделю» — было нечем, хотя Goal.metric_id
уже существовал и пункт «Measurable» в проработке цели ссылался на привязку,
которой негде было взяться.
"""
from sqlalchemy import select

from app.models import Goal, Metric

MISSING = "00000000-0000-0000-0000-000000000009"

BODY = {"title": "Минуты в Busuu за неделю", "unit": "мин",
        "direction": "higher_wins", "rival_label": "таргет", "rival_value": "105"}


async def _metric(client, **extra) -> dict:
    r = await client.post("/metrics", json={**BODY, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def _auto(session) -> Metric:
    m = Metric(title="Расходы месяца", unit="€", source="finance_auto",
               auto_kind="expenses_vs_prev_month", rival_kind="prev_period",
               direction="lower_wins")
    session.add(m)
    await session.commit()
    return m


# --- создание ---

async def test_create_manual_metric(client):
    m = await _metric(client)
    assert m["title"] == "Минуты в Busuu за неделю" and m["unit"] == "мин"
    assert m["source"] == "manual" and m["direction"] == "higher_wins"
    assert m["rival_value"] == "105.00", "формат вывода единый, как у остальных"
    assert m["my_value"] is None, "значения ещё нет — карточка ничего не измеряет"


async def test_created_metric_appears_on_the_board(client):
    await _metric(client)
    titles = [x["title"] for x in (await client.get("/metrics")).json()]
    assert titles == ["Минуты в Busuu за неделю"]


async def test_new_metrics_go_to_the_end(client):
    """Новая метрика встаёт в конец табло, а не перемешивает уже привычный
    порядок карточек на Пульте."""
    await _metric(client, title="Первая")
    await _metric(client, title="Вторая")
    assert [x["title"] for x in (await client.get("/metrics")).json()] == ["Первая", "Вторая"]


async def test_initial_value_can_be_set_at_once(client):
    m = await _metric(client, my_value="70")
    assert m["my_value"] == "70.00"
    assert m["is_green"] is False, "70 из 105 при higher_wins — ещё догоняешь"


async def test_blank_title_rejected(client):
    assert (await client.post("/metrics", json={**BODY, "title": "   "})).status_code == 400


async def test_bad_direction_rejected(client):
    r = await client.post("/metrics", json={**BODY, "direction": "вверх"})
    assert r.status_code == 400


async def test_bad_rival_kind_rejected(client):
    r = await client.post("/metrics", json={**BODY, "rival_kind": "нечто"})
    assert r.status_code == 400


async def test_garbage_value_rejected(client):
    assert (await client.post("/metrics", json={**BODY, "rival_value": "сто"})).status_code == 422


# --- правка ---

async def test_unit_and_direction_are_editable_on_manual(client):
    m = await _metric(client)
    r = await client.patch(f"/metrics/{m['id']}",
                           json={"unit": "часов", "direction": "lower_wins"})
    assert r.status_code == 200
    assert r.json()["unit"] == "часов" and r.json()["direction"] == "lower_wins"


async def test_auto_metric_keeps_its_unit_and_direction(client, session):
    """У авто-метрики единица и направление заданы её расчётом — правка
    сделала бы карточку враньём."""
    m = await _auto(session)
    r = await client.patch(f"/metrics/{m.id}", json={"direction": "higher_wins"})
    assert r.status_code == 400


async def test_hiding_a_metric_takes_it_off_the_board(client):
    m = await _metric(client)
    assert (await client.patch(f"/metrics/{m['id']}", json={"is_active": False})).status_code == 200
    assert (await client.get("/metrics")).json() == []


async def test_hidden_metric_can_come_back(client):
    m = await _metric(client)
    await client.patch(f"/metrics/{m['id']}", json={"is_active": False})
    await client.patch(f"/metrics/{m['id']}", json={"is_active": True})
    assert len((await client.get("/metrics")).json()) == 1


async def test_weekly_value_is_overwritten(client):
    """Метрика хранит одно текущее значение: раз в неделю оно переписывается,
    истории нет — это табло, а не график."""
    m = await _metric(client)
    await client.patch(f"/metrics/{m['id']}", json={"my_value": "70"})
    r = await client.patch(f"/metrics/{m['id']}", json={"my_value": "110"})
    assert r.json()["my_value"] == "110.00" and r.json()["is_green"] is True


# --- удаление ---

async def test_delete_manual_metric(client):
    m = await _metric(client)
    assert (await client.delete(f"/metrics/{m['id']}")).status_code == 204
    assert (await client.get("/metrics")).json() == []


async def test_auto_metric_cannot_be_deleted(client, session):
    """Сид заведёт её обратно при следующем деплое — удаление было бы
    иллюзией. Для авто-метрик есть скрытие."""
    m = await _auto(session)
    r = await client.delete(f"/metrics/{m.id}")
    assert r.status_code == 400 and "скрыть" in r.json()["detail"]


async def test_delete_missing_metric_is_404(client):
    assert (await client.delete(f"/metrics/{MISSING}")).status_code == 404


# --- связь с целью ---

async def test_metric_attached_to_goal_marks_measurable(client):
    m = await _metric(client)
    g = (await client.post("/goals", json={"title": "Выучить немецкий",
                                           "year_vision": "B2 за год",
                                           "metric_id": m["id"]})).json()
    by_key = {i["key"]: i for i in g["effectiveness"]}
    assert by_key["measurable"]["done"] is True


async def test_deleting_metric_keeps_the_goal_alive(client, session):
    """ON DELETE SET NULL: цель переживает удаление метрики, только пункт
    «Measurable» снова гаснет."""
    m = await _metric(client)
    g = (await client.post("/goals", json={"title": "Выучить немецкий",
                                           "year_vision": "B2 за год",
                                           "metric_id": m["id"]})).json()
    await client.delete(f"/metrics/{m['id']}")
    fresh = (await client.get(f"/goals/{g['id']}")).json()
    assert fresh["id"] == g["id"]
    by_key = {i["key"]: i for i in fresh["effectiveness"]}
    assert by_key["measurable"]["done"] is False
    assert (await session.scalars(select(Goal))).one().metric_id is None


async def test_goal_exposes_its_metric(client):
    """Экран цели должен показать привязанную метрику, а не только знать, что
    она есть: GoalOut принимал metric_id, но наружу его не отдавал."""
    m = await _metric(client)
    g = (await client.post("/goals", json={"title": "Выучить немецкий",
                                           "year_vision": "B2 за год",
                                           "metric_id": m["id"]})).json()
    assert g["metric_id"] == m["id"]
    assert g["metric_title"] == "Минуты в Busuu за неделю"


async def test_goal_without_metric_has_empty_fields(client):
    g = (await client.post("/goals", json={"title": "Полумарафон",
                                           "year_vision": "21 км"})).json()
    assert g["metric_id"] is None and g["metric_title"] is None
