from datetime import date

from app import daytime
from app.models import Goal


def _freeze(monkeypatch, d: date) -> None:
    monkeypatch.setattr(daytime, "today", lambda: d)


async def _goal(session, title="Финансовая подушка") -> Goal:
    g = Goal(title=title, sphere="Финансы", year_vision="полгода расходов на счету",
             week_target="отложить 300 €")
    session.add(g)
    await session.commit()
    return g


async def test_no_move_today(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    assert (await client.get("/moves/today")).json() is None


async def test_create_move_returns_chain(client, session, monkeypatch) -> None:
    """Цепочка §4.2 приезжает вместе с ходом — Пульт не делает второй запрос."""
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)

    r = await client.post("/moves", json={"goal_id": str(g.id), "title": "Перевести 100 €"})

    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Перевести 100 €" and body["done"] is False
    assert body["goal_week_target"] == "отложить 300 €"
    assert body["goal_year_vision"] == "полгода расходов на счету"
    assert (await client.get("/moves/today")).json()["id"] == body["id"]


async def test_second_move_same_day_rejected(client, session, monkeypatch) -> None:
    """Один экран — один вопрос: ход дня ровно один."""
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)
    await client.post("/moves", json={"goal_id": str(g.id), "title": "Первый"})

    r = await client.post("/moves", json={"goal_id": str(g.id), "title": "Второй"})
    assert r.status_code == 409


async def test_done_marks_and_touches_goal_progress(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)
    m = (await client.post("/moves", json={"goal_id": str(g.id), "title": "Ход"})).json()

    r = await client.post(f"/moves/{m['id']}/done")
    assert r.status_code == 200
    assert r.json()["done"] is True and r.json()["done_at"] is not None
    await session.refresh(g)
    assert g.last_progress_at is not None      # флаг «без движения 3 недели» сброшен


async def test_delete_frees_the_day(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)
    m = (await client.post("/moves", json={"goal_id": str(g.id), "title": "Ход"})).json()

    assert (await client.delete(f"/moves/{m['id']}")).status_code == 204
    assert (await client.get("/moves/today")).json() is None
    assert (await client.post("/moves", json={"goal_id": str(g.id), "title": "Другой"})).status_code == 201


async def test_move_requires_existing_goal(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    r = await client.post("/moves", json={
        "goal_id": "00000000-0000-0000-0000-000000000001", "title": "Ход"})
    assert r.status_code == 404


async def test_blank_title_rejected(client, session, monkeypatch) -> None:
    """Пробел проходит min_length=1, но после strip() — пустая строка: без
    этой проверки единственный ход дня сгорал бы вхолостую."""
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)
    r = await client.post("/moves", json={"goal_id": str(g.id), "title": " "})
    assert r.status_code == 400
    assert (await client.get("/moves/today")).json() is None


async def test_done_is_idempotent(client, session, monkeypatch) -> None:
    """Повторный тап по «сделано» не переписывает момент закрытия хода."""
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)
    m = (await client.post("/moves", json={"goal_id": str(g.id), "title": "Ход"})).json()

    first = (await client.post(f"/moves/{m['id']}/done")).json()
    second = (await client.post(f"/moves/{m['id']}/done")).json()

    assert first["done_at"] == second["done_at"]


async def test_create_move_race_returns_409(client, session, monkeypatch) -> None:
    """Гонка (двойной тап/две вкладки): SELECT-проверка может не увидеть
    параллельную вставку, но уникальный индекс в БД всё равно ловит конфликт —
    он обязан превращаться в 409, а не ронять запрос 500-й IntegrityError."""
    _freeze(monkeypatch, date(2026, 8, 16))
    g = await _goal(session)
    await client.post("/moves", json={"goal_id": str(g.id), "title": "Первый"})

    orig_scalar = session.scalar
    lied = False

    async def _lying_scalar(*a, **kw):
        # Один раз врём, что хода на сегодня нет — имитация гонки, когда
        # SELECT прошёл до параллельной вставки конкурента.
        nonlocal lied
        if not lied:
            lied = True
            return None
        return await orig_scalar(*a, **kw)

    monkeypatch.setattr(session, "scalar", _lying_scalar)

    r = await client.post("/moves", json={"goal_id": str(g.id), "title": "Второй"})
    assert r.status_code == 409
