from app.goal_checklist import AUTO_KEYS, KEYS

MISSING = "00000000-0000-0000-0000-000000000009"

BODY = {"title": "Полумарафон", "year_vision": "пробежать 21 км"}


async def _goal(client, **extra) -> dict:
    r = await client.post("/goals", json={**BODY, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _by_key(goal: dict) -> dict[str, dict]:
    return {item["key"]: item for item in goal["effectiveness"]}


# --- выдача цели ---

async def test_new_goal_carries_all_seventeen_items(client):
    """Строк в базе ещё нет, но пункты приходят все: их состав задаёт код, а
    не наличие записей."""
    g = await _goal(client)
    assert [i["key"] for i in g["effectiveness"]] == list(KEYS)
    assert g["effectiveness_total"] == 17


async def test_progress_counts_filled_fields_without_any_rows(client):
    """Цель со сроком и видением года уже проработана на два пункта — deadline
    и relevant — хотя в goal_checklist нет ни одной строки."""
    g = await _goal(client, due_date="2026-11-15")
    assert _by_key(g)["deadline"]["done"] is True
    assert _by_key(g)["relevant"]["done"] is True
    assert _by_key(g)["written"]["done"] is False
    assert g["effectiveness_done"] == 2


async def test_note_field_marks_written(client):
    g = await _goal(client, note="бегу ради выносливости")
    assert _by_key(g)["written"]["done"] is True


async def test_target_amount_marks_measurable(client):
    g = await _goal(client, target_minor=100000)
    assert _by_key(g)["measurable"]["done"] is True


async def test_pinned_marks_visible(client):
    g = await _goal(client)
    assert _by_key(g)["visible"]["done"] is False
    patched = (await client.patch(f"/goals/{g['id']}", json={"pinned": True})).json()
    assert _by_key(patched)["visible"]["done"] is True


async def test_start_date_and_review_rule_are_saved(client):
    g = await _goal(client)
    patched = (await client.patch(f"/goals/{g['id']}",
                                  json={"start_date": "2026-09-01",
                                        "review_rule": "weekly:mo"})).json()
    assert patched["start_date"] == "2026-09-01"
    assert patched["review_rule"] == "weekly:mo"
    assert _by_key(patched)["start_date"]["done"] is True
    assert _by_key(patched)["review"]["done"] is True


async def test_setting_review_rule_computes_next_date(client):
    g = await _goal(client)
    patched = (await client.patch(f"/goals/{g['id']}",
                                  json={"review_rule": "weekly:mo"})).json()
    assert patched["review_next_on"] is not None
    assert patched["review_due"] is False, "свежая сверка не может быть просроченной"


async def test_clearing_review_rule_clears_the_date(client):
    g = await _goal(client)
    await client.patch(f"/goals/{g['id']}", json={"review_rule": "weekly:mo"})
    cleared = (await client.patch(f"/goals/{g['id']}", json={"review_rule": None})).json()
    assert cleared["review_rule"] is None and cleared["review_next_on"] is None
    assert cleared["review_due"] is False


async def test_get_single_goal(client):
    g = await _goal(client)
    got = (await client.get(f"/goals/{g['id']}")).json()
    assert got["id"] == g["id"] and len(got["effectiveness"]) == 17


async def test_get_missing_goal_is_404(client):
    assert (await client.get(f"/goals/{MISSING}")).status_code == 404


async def test_list_carries_progress_too(client):
    """Карточка цели в списке показывает «8 из 17», значит прогресс нужен и в
    списочной выдаче, а не только у одной цели."""
    await _goal(client, due_date="2026-11-15")
    listed = (await client.get("/goals")).json()[0]
    assert listed["effectiveness_done"] == 2 and listed["effectiveness_total"] == 17


# --- заполнение пункта ---

async def test_note_creates_the_row_lazily(client):
    g = await _goal(client)
    r = await client.patch(f"/goals/{g['id']}/checklist/clarity",
                           json={"note": "перечитал вслух"})
    assert r.status_code == 200
    assert _by_key(r.json())["clarity"]["note"] == "перечитал вслух"


async def test_acknowledge_marks_reflective_item(client):
    g = await _goal(client)
    r = await client.patch(f"/goals/{g['id']}/checklist/as_order",
                           json={"acknowledged": True})
    assert _by_key(r.json())["as_order"]["done"] is True
    assert r.json()["effectiveness_done"] == 2, "плюс relevant от видения года"


async def test_acknowledge_can_be_taken_back(client):
    g = await _goal(client)
    await client.patch(f"/goals/{g['id']}/checklist/as_order", json={"acknowledged": True})
    r = await client.patch(f"/goals/{g['id']}/checklist/as_order",
                           json={"acknowledged": False})
    assert _by_key(r.json())["as_order"]["done"] is False


async def test_second_patch_updates_the_same_row(client):
    g = await _goal(client)
    await client.patch(f"/goals/{g['id']}/checklist/reward", json={"note": "первая"})
    r = await client.patch(f"/goals/{g['id']}/checklist/reward", json={"note": "вторая"})
    assert _by_key(r.json())["reward"]["note"] == "вторая"


async def test_auto_item_cannot_be_acknowledged(client):
    """Иначе прогресс станет самооценкой: галочка «Дедлайн» при пустом сроке."""
    g = await _goal(client)
    r = await client.patch(f"/goals/{g['id']}/checklist/deadline",
                           json={"acknowledged": True})
    assert r.status_code == 400
    assert "автоматически" in r.json()["detail"]


async def test_note_on_auto_item_is_allowed_but_does_not_mark_it(client):
    g = await _goal(client)
    r = await client.patch(f"/goals/{g['id']}/checklist/deadline",
                           json={"note": "почему именно ноябрь"})
    assert r.status_code == 200
    assert _by_key(r.json())["deadline"]["note"] == "почему именно ноябрь"
    assert _by_key(r.json())["deadline"]["done"] is False


async def test_unknown_key_rejected(client):
    g = await _goal(client)
    r = await client.patch(f"/goals/{g['id']}/checklist/нет-такого", json={"note": "x"})
    assert r.status_code == 400


async def test_patch_on_missing_goal_is_404(client):
    assert (await client.patch(f"/goals/{MISSING}/checklist/clarity",
                               json={"note": "x"})).status_code == 404


async def test_full_pass_reaches_seventeen(client):
    g = await _goal(client, note="бегу ради выносливости", target_minor=100000,
                    due_date="2026-11-15")
    await client.patch(f"/goals/{g['id']}",
                       json={"pinned": True, "start_date": "2026-09-01",
                             "review_rule": "monthly:1"})
    for key in KEYS:
        if key not in AUTO_KEYS:
            await client.patch(f"/goals/{g['id']}/checklist/{key}",
                               json={"acknowledged": True, "note": "продумано"})
    got = (await client.get(f"/goals/{g['id']}")).json()
    assert got["effectiveness_done"] == 17


async def test_deleting_goal_removes_checklist_rows(client):
    g = await _goal(client)
    await client.patch(f"/goals/{g['id']}/checklist/clarity", json={"note": "есть"})
    assert (await client.delete(f"/goals/{g['id']}")).status_code == 204
    assert (await client.get(f"/goals/{g['id']}")).status_code == 404


async def test_note_and_acknowledge_do_not_produce_two_rows(client, session):
    """Найдено в браузере: onBlur заметки и клик «Проработано» уходят почти
    одновременно, оба видят «строки нет» и вставляют её — вторая вставка падала
    на составном ключе пятисоткой. Пишем через upsert, поэтому строка одна, а
    поля не затирают друг друга."""
    from sqlalchemy import func, select

    from app.models import GoalChecklistItem

    g = await _goal(client)
    await client.patch(f"/goals/{g['id']}/checklist/first_person",
                       json={"note": "я пробегаю полумарафон"})
    r = await client.patch(f"/goals/{g['id']}/checklist/first_person",
                           json={"note": "я пробегаю полумарафон", "acknowledged": True})
    assert r.status_code == 200
    assert await session.scalar(
        select(func.count()).select_from(GoalChecklistItem)) == 1
    item = _by_key(r.json())["first_person"]
    assert item["done"] is True and item["note"] == "я пробегаю полумарафон"


async def test_note_only_patch_keeps_the_acknowledgement(client):
    """Заметка, долетевшая позже подтверждения, не должна снимать отметку:
    в теле её нет, значит трогать нечего."""
    g = await _goal(client)
    await client.patch(f"/goals/{g['id']}/checklist/first_person",
                       json={"acknowledged": True})
    r = await client.patch(f"/goals/{g['id']}/checklist/first_person",
                           json={"note": "дописал"})
    assert _by_key(r.json())["first_person"]["done"] is True
