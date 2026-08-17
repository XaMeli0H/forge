import asyncio
import os

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Obligation
from app.routers import obligations as ob
from app.schemas import ObligationIn

LIMIT = 5

TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://finance:finance@localhost:5433/finance_test",
)


async def _fill(client, n: int) -> None:
    for i in range(n):
        r = await client.post("/obligations", json={"title": f"Обязательство {i + 1}"})
        assert r.status_code == 201, r.text


async def test_take_and_list(client, session) -> None:
    await _fill(client, 2)
    body = (await client.get("/obligations")).json()
    assert body["count"] == 2 and body["limit"] == LIMIT and body["over_limit"] is False
    assert len(body["active"]) == 2 and body["released"] == []


async def test_sixth_is_rejected_with_the_list_to_choose_from(client, session) -> None:
    """Не «вы уверены?», а выбор: что снимешь (§1 Ответственность)."""
    await _fill(client, LIMIT)
    r = await client.post("/obligations", json={"title": "Шестое"})
    assert r.status_code == 409
    body = r.json()["detail"]
    assert body["limit"] == LIMIT and len(body["active"]) == LIMIT


async def test_conscious_override_lets_it_through(client, session) -> None:
    await _fill(client, LIMIT)
    r = await client.post("/obligations", json={"title": "Шестое", "force": True})
    assert r.status_code == 201
    body = (await client.get("/obligations")).json()
    assert body["count"] == 6 and body["over_limit"] is True


async def test_release_frees_a_slot(client, session) -> None:
    await _fill(client, LIMIT)
    first = (await client.get("/obligations")).json()["active"][0]
    assert (await client.post(f"/obligations/{first['id']}/release")).status_code == 200

    assert (await client.post("/obligations", json={"title": "Шестое"})).status_code == 201
    body = (await client.get("/obligations")).json()
    assert body["count"] == LIMIT and len(body["released"]) == 1


async def test_release_is_not_deletion(client, session) -> None:
    """§8: ничего не терять безвозвратно."""
    await _fill(client, 1)
    one = (await client.get("/obligations")).json()["active"][0]
    await client.post(f"/obligations/{one['id']}/release")
    assert await session.scalar(select(func.count()).select_from(Obligation)) == 1


async def test_restore_returns_it_to_active(client, session) -> None:
    await _fill(client, 1)
    one = (await client.get("/obligations")).json()["active"][0]
    await client.post(f"/obligations/{one['id']}/release")
    assert (await client.post(f"/obligations/{one['id']}/restore")).status_code == 200
    assert (await client.get("/obligations")).json()["count"] == 1


async def test_restore_over_limit_needs_force(client, session) -> None:
    await _fill(client, 1)
    one = (await client.get("/obligations")).json()["active"][0]
    await client.post(f"/obligations/{one['id']}/release")
    await _fill(client, LIMIT)
    assert (await client.post(f"/obligations/{one['id']}/restore")).status_code == 409


async def test_blank_title_rejected(client, session) -> None:
    """Пробел проходит min_length=1, но после strip() — пустая строка: без
    этой проверки в лимит из пяти обещаний утекало бы пустое место."""
    r = await client.post("/obligations", json={"title": "   "})
    assert r.status_code == 400
    assert (await client.get("/obligations")).json()["count"] == 0


async def test_two_concurrent_takes_at_the_limit_dont_both_get_through(
    session, monkeypatch
) -> None:
    """Гонка на границе лимита: FOR UPDATE в _active() блокирует только уже
    существующие строки — саму вставку конкурента он не показывает. Без
    отдельной сериализации оба параллельных «беру» читают один и тот же
    count=4 и оба проходят проверку — 6 обязательств вместо 5.

    Интерлив воспроизведён явно, а не отдан на волю планировщика: A
    останавливается сразу после захвата advisory-лока и ждёт команды
    продолжить — только когда B, стартовавший в этот момент, подтверждённо
    заблокировался на том же локе (таймаутом), тест отпускает A. Так гонка
    не зависит от того, кто как быстро выполнит локальный запрос к БД."""
    for i in range(LIMIT - 1):
        session.add(Obligation(title=f"O{i}"))
    await session.commit()

    a_locked = asyncio.Event()
    let_a_continue = asyncio.Event()
    orig_lock = ob._lock_obligations

    async def _lock_then_pause(s):
        await orig_lock(s)
        if s is session:
            a_locked.set()
            await let_a_continue.wait()   # держим лок открытым, пока B не заблокируется на нём

    monkeypatch.setattr(ob, "_lock_obligations", _lock_then_pause)

    engine2 = create_async_engine(TEST_URL)
    maker2 = async_sessionmaker(engine2, expire_on_commit=False)
    async with maker2() as s2:
        task_a = asyncio.create_task(ob.take(ObligationIn(title="A"), session))
        await a_locked.wait()   # A держит лок и ждёт нашей команды — транзакция точно открыта

        task_b = asyncio.create_task(ob.take(ObligationIn(title="B"), s2))
        # B должен реально заблокироваться на локе, который держит A, а не
        # проскочить мимо него.
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(asyncio.shield(task_b), timeout=0.3)

        let_a_continue.set()          # отпускаем A: он досчитает и закоммитит
        a_result = await task_a       # A коммитит, лок освобождается
        with pytest.raises(HTTPException) as exc_info:
            await task_b              # теперь B видит уже 5 строк и падает в 409
        assert exc_info.value.status_code == 409

    assert a_result["title"] == "A"
    count = await session.scalar(
        select(func.count()).select_from(Obligation).where(Obligation.released_at.is_(None))
    )
    assert count == LIMIT
    await engine2.dispose()
