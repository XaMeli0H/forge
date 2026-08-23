"""Цель создаётся вместе с карточкой и живёт на доске.

Эффективность цели — это качество её заполнения по 17 пунктам; в выдаче она
называется effectiveness_*, а имя checklist_* освободилось под свободные
чек-листы карточки.
"""
from sqlalchemy import func, select

from app.models import Card, Goal

BODY = {"title": "Полумарафон", "year_vision": "21 км"}


async def _board(client, name: str = "Доска") -> dict:
    b = (await client.post("/boards", json={"name": name})).json()
    b["columns"] = (await client.get(f"/boards/{b['id']}/full")).json()["columns"]
    return b


async def _goal(client, **extra) -> dict:
    r = await client.post("/goals", json={**BODY, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def _brief(client, board: dict, column: int = 0) -> list[dict]:
    cols = (await client.get(f"/boards/{board['id']}/full")).json()["columns"]
    return cols[column]["cards"]


async def test_goal_gets_a_card_in_the_named_column(client):
    b = await _board(client)
    g = await _goal(client, column_id=b["columns"][1]["id"])
    assert g["card_id"] is not None
    assert [c["title"] for c in await _brief(client, b, 1)] == ["Полумарафон"]


async def test_without_column_the_card_lands_on_the_first_board(client):
    """Доска почти всегда одна — требовать колонку значило бы плодить 400
    там, где выбор очевиден."""
    b = await _board(client)
    await _goal(client)
    assert [c["title"] for c in await _brief(client, b)] == ["Полумарафон"]


async def test_goal_card_is_marked_as_a_goal(client):
    b = await _board(client)
    await _goal(client)
    brief = (await _brief(client, b))[0]
    assert brief["is_goal"] is True
    assert brief["goal_id"] is None, "карточка-цель не служит цели, она ею является"


async def test_plain_card_is_not_a_goal(client):
    b = await _board(client)
    await client.post("/cards", json={"column_id": b["columns"][0]["id"], "title": "Задача"})
    brief = (await _brief(client, b))[0]
    assert brief["is_goal"] is False and brief["effectiveness_pct"] is None


async def test_effectiveness_grows_with_filling(client):
    b = await _board(client)
    g = await _goal(client)
    # Видение года заполнено — один пункт из семнадцати.
    assert g["effectiveness_done"] == 1 and g["effectiveness_total"] == 17
    assert g["effectiveness_pct"] == 6
    patched = (await client.patch(f"/goals/{g['id']}",
                                  json={"due_date": "2026-11-15"})).json()
    assert patched["effectiveness_done"] == 2 and patched["effectiveness_pct"] == 12


async def test_effectiveness_shows_on_the_board(client):
    b = await _board(client)
    await _goal(client)
    assert (await _brief(client, b))[0]["effectiveness_pct"] == 6


async def test_checklist_names_are_free_for_the_card(client):
    """checklist_* у цели переехало в effectiveness_*, и имя освободилось."""
    b = await _board(client)
    g = await _goal(client)
    assert "checklist_done" not in g and "effectiveness_done" in g
    brief = (await _brief(client, b))[0]
    assert brief["checklist_done"] == 0, "это счётчик свободных чек-листов карточки"


async def test_deleting_the_card_deletes_the_goal(client, session):
    b = await _board(client)
    g = await _goal(client)
    assert (await client.delete(f"/cards/{g['card_id']}")).status_code == 204
    assert await session.scalar(select(func.count()).select_from(Goal)) == 0


async def test_deleting_the_goal_deletes_its_card(client, session):
    """Обратная сторона того же: цель без карточки не существует."""
    b = await _board(client)
    g = await _goal(client)
    await client.delete(f"/goals/{g['id']}")
    assert await session.scalar(select(func.count()).select_from(Card)) == 0


async def test_goal_card_moves_like_any_other(client):
    b = await _board(client)
    g = await _goal(client)
    await client.post(f"/cards/{g['card_id']}/move",
                      json={"to_column_id": b["columns"][1]["id"], "to_index": 0})
    assert [c["title"] for c in await _brief(client, b, 1)] == ["Полумарафон"]
    assert (await _brief(client, b, 1))[0]["is_goal"] is True


async def test_card_of_a_goal_exposes_it(client):
    b = await _board(client)
    g = await _goal(client)
    card = (await client.get(f"/cards/{g['card_id']}")).json()
    assert card["is_goal"] is True and card["goal_title"] == "Полумарафон"


async def test_goal_on_a_clean_base_creates_the_first_board(client):
    """Состояние, в котором цель создать нельзя, приложению не нужно: на
    чистой базе заводим стартовую доску вместо отказа."""
    g = await _goal(client)
    boards = (await client.get("/boards")).json()
    assert len(boards) == 1
    card = (await client.get(f"/cards/{g['card_id']}")).json()
    assert card["board_name"] == boards[0]["name"]


async def test_card_carries_its_own_goal_id(client):
    """Карточке-цели нужен id её цели: goal_id отвечает на другой вопрос —
    какой цели карточка служит."""
    await _board(client)
    g = await _goal(client)
    card = (await client.get(f"/cards/{g['card_id']}")).json()
    assert card["own_goal_id"] == g["id"] and card["goal_id"] is None
