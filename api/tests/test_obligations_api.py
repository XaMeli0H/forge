import asyncio
import contextlib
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


async def test_release_twice_keeps_original_time(client, session) -> None:
    """Повторный release не должен перезаписывать released_at — момент
    снятия случается один раз, как done_at у хода дня."""
    await _fill(client, 1)
    one = (await client.get("/obligations")).json()["active"][0]
    first = await client.post(f"/obligations/{one['id']}/release")
    second = await client.post(f"/obligations/{one['id']}/release")
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["released_at"] == second.json()["released_at"]


async def test_restore_already_active_is_a_noop(client, session) -> None:
    """Двойной тап/отставшая вкладка: restore уже активного обязательства
    ничего не добавляет к активным, поэтому не должен спрашивать «что
    снимешь?», даже когда лимит уже выбран целиком."""
    await _fill(client, LIMIT)
    one = (await client.get("/obligations")).json()["active"][0]
    r = await client.post(f"/obligations/{one['id']}/restore")
    assert r.status_code == 200
    body = (await client.get("/obligations")).json()
    assert body["count"] == LIMIT and body["over_limit"] is False


async def test_blank_title_rejected(client, session) -> None:
    """Пробел проходит min_length=1, но после strip() — пустая строка: без
    этой проверки в лимит из пяти обещаний утекало бы пустое место."""
    r = await client.post("/obligations", json={"title": "   "})
    assert r.status_code == 400
    assert (await client.get("/obligations")).json()["count"] == 0


async def test_two_concurrent_takes_at_the_limit_dont_both_get_through(
    session, monkeypatch
) -> None:
    """Гонка на границе лимита: строчная блокировка (FOR UPDATE) на SELECT
    блокирует только уже существующие строки — саму вставку конкурента она
    не показывает. Без отдельной сериализации (advisory-лок в
    _lock_obligations) оба параллельных «беру» читают один и тот же count=4
    и оба проходят проверку — 6 обязательств вместо 5. Проверено вживую на
    наивной версии без advisory-лока: ровно так и происходит.

    Интерлив воспроизведён явно, а не отдан на волю планировщика: A
    останавливается сразу после захвата advisory-лока и ждёт команды
    продолжить — только когда B, стартовавший в этот момент, подтверждённо
    заблокировался на том же локе (таймаутом), тест отпускает A. Так гонка
    не зависит от того, кто как быстро выполнит локальный запрос к БД.

    Все ожидания здесь — с явным таймаутом. Хук цепляется к приватной
    _lock_obligations через monkeypatch: если её переименуют/заинлайнят и
    перестанут звать, событие a_locked никогда не выставится — без таймаута
    тест не упал бы, а завис навсегда (ровно так уронили прогон при ревью).
    Тест обязан падать с понятной причиной, а не висеть."""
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
    s2 = maker2()
    task_a = asyncio.create_task(ob.take(ObligationIn(title="A"), session))
    task_b: asyncio.Task | None = None
    try:
        try:
            await asyncio.wait_for(a_locked.wait(), timeout=5)
        except TimeoutError:
            pytest.fail(
                "A не захватил advisory-лок за 5с — хук на _lock_obligations "
                "не сработал (её переименовали/перестали звать?), гонку "
                "воспроизвести не удалось"
            )

        task_b = asyncio.create_task(ob.take(ObligationIn(title="B"), s2))
        # B должен реально заблокироваться на локе, который держит A, а не
        # проскочить мимо него.
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(asyncio.shield(task_b), timeout=0.3)

        let_a_continue.set()          # отпускаем A: он досчитает и закоммитит
        a_result = await asyncio.wait_for(task_a, timeout=5)   # A коммитит, лок освобождается
        with pytest.raises(HTTPException) as exc_info:
            # теперь B видит уже 5 строк и падает в 409
            await asyncio.wait_for(task_b, timeout=5)
        assert exc_info.value.status_code == 409

        assert a_result["title"] == "A"
        count = await session.scalar(
            select(func.count()).select_from(Obligation).where(Obligation.released_at.is_(None))
        )
        assert count == LIMIT
    finally:
        # На случай падения раньше срока: отпускаем A (если он ещё ждёт),
        # отменяем обе задачи и закрываем второе соединение — иначе
        # незакоммиченная транзакция с открытым локом переживёт тест и
        # заблокирует drop_all в следующем (session-фикстура пересоздаёт
        # схему на каждый тест).
        let_a_continue.set()
        for t in (task_a, task_b):
            if t is not None and not t.done():
                t.cancel()
        for t in (task_a, task_b):
            if t is not None:
                with contextlib.suppress(BaseException):
                    await t
        await s2.close()
        await engine2.dispose()
