# Роли операций — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Операция может получить роль (выдача долга / компенсация / снятие наличных) и перестать врать в «потрачено»; строку импорта можно пропустить.

**Architecture:** Роль живёт на самой операции: `Transaction.kind` получает значение `compensation`, добавляется колонка `offsets_transaction_id` (якорь компенсации). Роли ставятся одним эндпоинтом `POST /transactions/{id}/role` и снимаются `DELETE`. Тот же набор доступен в предпросмотре импорта через расширенный список `overrides`.

**Tech Stack:** FastAPI + SQLAlchemy 2 (async) + Alembic + Postgres; React 19 + react-router 7 + TanStack Query 5 + Tailwind 4; pytest (`asyncio_mode=auto`), vitest.

**Spec:** `docs/superpowers/specs/2026-08-16-transaction-roles-design.md`

## Global Constraints

- Деньги — минорные целые, база EUR. Валюта берётся со счёта.
- Весь текст интерфейса и сообщения об ошибках — на русском.
- Тесты api: `cd api && uv run pytest`. Нужна БД: `docker compose up -d db` (Postgres :5433). При ошибке `cannot drop table ... depends` — `docker exec -i santo-domingo-db-1 psql -U finance -d postgres -c "DROP DATABASE IF EXISTS finance_test WITH (FORCE);"`.
- Тесты web: `cd web && npm test`; сборка `npm run build`; линт `npm run lint`. Юниты только на чистую логику в `src/lib` — компонентных тестов в репо нет.
- Никаких хардкодов цвета в web: только токены темы (`bg-srf`, `bg-srf-over`, `border-line`, `text-dim`, `text-accent`, `text-neg`, `bg-accent-dim`). Оверлеи — `bg-srf-over`, иначе просвечивают в Aurora.
- Комментарии — только про неочевидное «почему», по-русски.
- Коммиты с `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- Текущая голова миграций — `0008`.

---

### Task 1: Модель и миграция 0009

**Files:**
- Modify: `api/app/models.py` (класс `Transaction`)
- Create: `api/alembic/versions/0009_tx_roles.py`
- Test: `api/tests/test_models_roles.py`

**Interfaces:**
- Produces: `Transaction.offsets_transaction_id: uuid.UUID | None`; допустимое значение `Transaction.kind == "compensation"`.

- [ ] **Step 1: Написать падающий тест**

Создать `api/tests/test_models_roles.py`:

```python
from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Account, Transaction


async def _tx(session, account_id, amount: int, **kw) -> Transaction:
    t = Transaction(
        account_id=account_id, amount_minor=amount, currency="EUR",
        amount_base_minor=amount, occurred_at=datetime.now(timezone.utc),
        source="manual", **kw)
    session.add(t)
    await session.flush()
    return t


async def test_compensation_points_at_anchor(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    anchor = await _tx(session, acc.id, -4500)
    comp = await _tx(session, acc.id, 4000, kind="compensation",
                     offsets_transaction_id=anchor.id)
    await session.commit()

    got = await session.scalar(
        select(Transaction).where(Transaction.kind == "compensation"))
    assert got.offsets_transaction_id == anchor.id
    assert comp.kind == "compensation"


async def test_offsets_is_nullable_by_default(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    t = await _tx(session, acc.id, -100)
    await session.commit()
    assert t.offsets_transaction_id is None
    assert t.kind == "regular"


async def test_deleting_anchor_keeps_compensation(session) -> None:
    """ON DELETE SET NULL: удаление траты не должно ронять компенсацию. Категория
    у неё скопирована, поэтому из статистики она вычитается по-прежнему."""
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    anchor = await _tx(session, acc.id, -4500)
    comp = await _tx(session, acc.id, 4000, kind="compensation",
                     offsets_transaction_id=anchor.id)
    await session.commit()
    comp_id = comp.id

    await session.delete(anchor)
    await session.commit()
    session.expire_all()

    got = await session.get(Transaction, comp_id)
    assert got is not None
    assert got.kind == "compensation"
    assert got.offsets_transaction_id is None
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_models_roles.py -q`
Expected: FAIL — `TypeError: 'offsets_transaction_id' is an invalid keyword argument for Transaction`.

- [ ] **Step 3: Добавить колонку в модель**

В `api/app/models.py`, в классе `Transaction`, сразу после строки с `matched_transaction_id`:

```python
    # Якорь компенсации: операция, трату по которой она гасит. ON DELETE SET NULL —
    # категория уже скопирована с якоря, поэтому потеря ссылки не ломает статистику.
    offsets_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
```

- [ ] **Step 4: Убедиться, что тест проходит**

Run: `cd api && uv run pytest tests/test_models_roles.py -q`
Expected: PASS (3 passed). Таблицы в тестах строятся из `Base.metadata`, миграция для них не нужна.

- [ ] **Step 5: Написать миграцию**

Создать `api/alembic/versions/0009_tx_roles.py`:

```python
"""роли операций: якорь компенсации

Revision ID: 0009
Revises: 0008
Create Date: 2026-08-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('transactions', sa.Column('offsets_transaction_id', UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_tx_offsets_tx', 'transactions', 'transactions',
        ['offsets_transaction_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_tx_offsets_tx', 'transactions', type_='foreignkey')
    op.drop_column('transactions', 'offsets_transaction_id')
```

- [ ] **Step 6: Проверить, что миграция совпадает с моделями**

Тесты строят схему из `Base.metadata` и рассинхрон с миграцией НЕ ловят — проверяем отдельно:

```bash
cd api
docker exec -i santo-domingo-db-1 psql -U finance -d postgres -c "DROP DATABASE IF EXISTS migcheck WITH (FORCE);" -c "CREATE DATABASE migcheck;"
DATABASE_URL=postgresql+asyncpg://finance:finance@localhost:5433/migcheck uv run alembic upgrade head
DATABASE_URL=postgresql+asyncpg://finance:finance@localhost:5433/migcheck uv run python -c "
import asyncio
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.ext.asyncio import create_async_engine
from app.config import settings
from app.db import Base
from app import models

def _diff(conn):
    return compare_metadata(MigrationContext.configure(conn), Base.metadata)

async def main():
    e = create_async_engine(settings.database_url)
    async with e.connect() as c:
        diffs = await c.run_sync(_diff)
    await e.dispose()
    for d in diffs: print(d)
    print('TOTAL DIFFS:', len(diffs))

asyncio.run(main())
"
docker exec -i santo-domingo-db-1 psql -U finance -d postgres -c "DROP DATABASE IF EXISTS migcheck WITH (FORCE);"
```

Expected: `TOTAL DIFFS: 0`

- [ ] **Step 7: Коммит**

```bash
git add api/app/models.py api/alembic/versions/0009_tx_roles.py api/tests/test_models_roles.py
git commit -m "feat(api): якорь компенсации в модели операций + миграция 0009"
```

---

### Task 2: Чистая логика валидации ролей

**Files:**
- Create: `api/app/tx_roles.py`
- Test: `api/tests/test_tx_roles.py`

**Interfaces:**
- Produces: `ROLES: tuple[str, ...]`; `check_compensation(...) -> str | None`; `check_debt_issue(...) -> str | None`; `check_cash(...) -> str | None`. Все три возвращают текст ошибки или `None`, если всё в порядке.

- [ ] **Step 1: Написать падающий тест**

Создать `api/tests/test_tx_roles.py`:

```python
from app.tx_roles import ROLES, check_cash, check_compensation, check_debt_issue


def test_roles_list() -> None:
    assert ROLES == ("debt_issue", "compensation", "cash")


def _comp(**kw) -> str | None:
    base = dict(same_tx=False, anchor_kind="regular", anchor_amount_minor=-4500,
                amount_minor=4000, anchor_currency="EUR", currency="EUR")
    return check_compensation(**{**base, **kw})


def test_compensation_ok() -> None:
    assert _comp() is None


def test_compensation_rejects_self_anchor() -> None:
    assert _comp(same_tx=True) is not None


def test_compensation_rejects_compensation_as_anchor() -> None:
    assert _comp(anchor_kind="compensation") is not None


def test_compensation_rejects_currency_mismatch() -> None:
    assert _comp(currency="UAH") is not None


def test_compensation_must_be_positive() -> None:
    assert _comp(amount_minor=-100) is not None
    assert _comp(amount_minor=0) is not None


def test_compensation_anchor_must_be_expense() -> None:
    assert _comp(anchor_amount_minor=4500) is not None


def test_debt_issue_lent_is_expense() -> None:
    assert check_debt_issue(direction="lent", amount_minor=-15000,
                            currency="EUR", debt_currency="EUR") is None
    assert check_debt_issue(direction="lent", amount_minor=15000,
                            currency="EUR", debt_currency="EUR") is not None


def test_debt_issue_borrowed_is_income() -> None:
    assert check_debt_issue(direction="borrowed", amount_minor=15000,
                            currency="EUR", debt_currency="EUR") is None
    assert check_debt_issue(direction="borrowed", amount_minor=-15000,
                            currency="EUR", debt_currency="EUR") is not None


def test_debt_issue_rejects_currency_mismatch() -> None:
    assert check_debt_issue(direction="lent", amount_minor=-15000,
                            currency="UAH", debt_currency="EUR") is not None


def test_cash_rejects_zero() -> None:
    assert check_cash(amount_minor=-30000) is None
    assert check_cash(amount_minor=30000) is None
    assert check_cash(amount_minor=0) is not None
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_tx_roles.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.tx_roles'`.

- [ ] **Step 3: Написать модуль**

Создать `api/app/tx_roles.py`:

```python
"""Чистая проверка ролей операций — без БД, чтобы покрыть юнитами.

Каждая функция возвращает текст ошибки для HTTP 400 или None, если всё в порядке.
"""

ROLES: tuple[str, ...] = ("debt_issue", "compensation", "cash")


def check_compensation(*, same_tx: bool, anchor_kind: str, anchor_amount_minor: int,
                       amount_minor: int, anchor_currency: str, currency: str) -> str | None:
    if same_tx:
        return "нельзя привязать операцию к самой себе"
    if anchor_kind == "compensation":
        return "якорем не может быть другая компенсация"
    if currency != anchor_currency:
        return "валюта компенсации не совпадает с валютой траты"
    if amount_minor <= 0:
        return "компенсация должна быть приходом"
    if anchor_amount_minor >= 0:
        return "якорем может быть только трата"
    return None


def check_debt_issue(*, direction: str, amount_minor: int,
                     currency: str, debt_currency: str) -> str | None:
    if currency != debt_currency:
        return "валюта операции не совпадает с валютой долга"
    if direction == "lent" and amount_minor >= 0:
        return "выдача долга «мне должны» — это расход"
    if direction == "borrowed" and amount_minor <= 0:
        return "получение долга «я должен» — это приход"
    return None


def check_cash(*, amount_minor: int) -> str | None:
    # Знак не проверяем: механика одинаково работает и на снятие, и на взнос —
    # парная запись создаётся с обратным знаком.
    if amount_minor == 0:
        return "нулевую операцию нельзя разнести в наличные"
    return None
```

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `cd api && uv run pytest tests/test_tx_roles.py -q`
Expected: PASS (12 passed).

- [ ] **Step 5: Коммит**

```bash
git add api/app/tx_roles.py api/tests/test_tx_roles.py
git commit -m "feat(api): чистая валидация ролей операций"
```

---

### Task 3: Эндпоинт установки и снятия роли

**Files:**
- Modify: `api/app/schemas.py` (добавить `TxRoleIn`, поле в `TxOut`)
- Modify: `api/app/routers/transactions.py` (импорты, `_clear_role`, два эндпоинта, ограничение в `patch_tx`)
- Modify: `api/app/routers/imports.py` (вынести `_get_or_create_cash` в `app/cash.py`)
- Create: `api/app/cash.py`
- Test: `api/tests/test_tx_roles_api.py`

**Interfaces:**
- Consumes: `app.tx_roles.ROLES`, `check_compensation`, `check_debt_issue`, `check_cash` (Task 2); `Transaction.offsets_transaction_id` (Task 1).
- Produces: `app.cash.get_or_create(s) -> Account`; `POST /transactions/{id}/role`; `DELETE /transactions/{id}/role`; `TxOut.offsets_transaction_id`.

- [ ] **Step 1: Написать падающий тест**

Создать `api/tests/test_tx_roles_api.py`:

```python
from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Account, Category, Debt, Transaction


async def _acc(session, name="C24", currency="EUR", kind="bank") -> Account:
    a = Account(name=name, currency=currency, kind=kind)
    session.add(a)
    await session.flush()
    return a


async def _tx(session, acc, amount: int, **kw) -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency=acc.currency,
        amount_base_minor=amount, occurred_at=datetime.now(timezone.utc),
        source="manual", **kw)
    session.add(t)
    await session.flush()
    return t


async def test_compensation_copies_anchor_category(client, session) -> None:
    acc = await _acc(session)
    cat = Category(name="Кафе и рестораны", icon="🍽")
    session.add(cat)
    await session.flush()
    anchor = await _tx(session, acc, -4500, category_id=cat.id)
    comp = await _tx(session, acc, 4000)
    await session.commit()

    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "compensation"
    assert body["category_id"] == str(cat.id)
    assert body["offsets_transaction_id"] == str(anchor.id)


async def test_compensation_validation(client, session) -> None:
    acc = await _acc(session)
    anchor = await _tx(session, acc, -4500)
    comp = await _tx(session, acc, 4000)
    income = await _tx(session, acc, 9000)
    await session.commit()

    # якорь — приход, не трата
    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(income.id)})
    assert r.status_code == 400
    # сама на себя
    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(comp.id)})
    assert r.status_code == 400
    # якоря нет
    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation",
        "offsets_transaction_id": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 404
    # трату нельзя пометить компенсацией
    r = await client.post(f"/transactions/{anchor.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 400


async def test_debt_issue_role(client, session) -> None:
    acc = await _acc(session)
    d = Debt(direction="lent", counterparty="Виктор", amount_minor=15000,
             currency="EUR", issued_at=datetime.now(timezone.utc).date())
    session.add(d)
    await session.flush()
    tx = await _tx(session, acc, -15000)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={
        "role": "debt_issue", "debt_id": str(d.id)})
    assert r.status_code == 200 and r.json()["kind"] == "debt"
    got = await session.get(Transaction, tx.id)
    await session.refresh(got)
    assert got.is_debt_issue is True and got.debt_id == d.id
    # выдача не считается возвратом — долг остаётся открытым
    assert (await session.get(Debt, d.id)).status == "open"


async def test_debt_issue_rejects_wrong_sign(client, session) -> None:
    acc = await _acc(session)
    d = Debt(direction="lent", counterparty="Виктор", amount_minor=15000,
             currency="EUR", issued_at=datetime.now(timezone.utc).date())
    session.add(d)
    await session.flush()
    tx = await _tx(session, acc, 15000)      # приход, а «мне должны» — расход
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={
        "role": "debt_issue", "debt_id": str(d.id)})
    assert r.status_code == 400


async def test_cash_role_creates_and_removes_pair(client, session) -> None:
    acc = await _acc(session)
    cash = await _acc(session, name="Наличные", kind="cash")
    tx = await _tx(session, acc, -30000)
    await session.commit()

    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 200 and r.json()["kind"] == "transfer"
    pairs = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    assert len(pairs) == 1 and pairs[0].amount_minor == 30000
    assert pairs[0].matched_transaction_id == tx.id

    # снятие роли убирает парную запись
    r = await client.delete(f"/transactions/{tx.id}/role")
    assert r.status_code == 200 and r.json()["kind"] == "regular"
    assert list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id))) == []


async def test_cash_role_reuses_seeded_cash_account(client, session) -> None:
    acc = await _acc(session)
    cash = await _acc(session, name="Наличные", kind="cash")
    tx = await _tx(session, acc, -30000)
    await session.commit()

    await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    accs = list(await session.scalars(
        select(Account).where(Account.name == "Наличные")))
    assert len(accs) == 1 and accs[0].id == cash.id


async def test_role_replaces_previous(client, session) -> None:
    acc = await _acc(session)
    await _acc(session, name="Наличные", kind="cash")
    anchor = await _tx(session, acc, -4500)
    tx = await _tx(session, acc, 4000)
    await session.commit()

    await client.post(f"/transactions/{tx.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    # смена роли на «наличные» очищает якорь компенсации
    r = await client.post(f"/transactions/{tx.id}/role", json={"role": "cash"})
    assert r.status_code == 200
    got = await session.get(Transaction, tx.id)
    await session.refresh(got)
    assert got.kind == "transfer" and got.offsets_transaction_id is None


async def test_unknown_role_and_missing_tx(client, session) -> None:
    acc = await _acc(session)
    tx = await _tx(session, acc, -100)
    await session.commit()
    assert (await client.post(f"/transactions/{tx.id}/role",
                              json={"role": "чепуха"})).status_code == 400
    bad = "00000000-0000-0000-0000-000000000000"
    assert (await client.post(f"/transactions/{bad}/role",
                              json={"role": "cash"})).status_code == 404
    assert (await client.delete(f"/transactions/{bad}/role")).status_code == 404
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_tx_roles_api.py -q`
Expected: FAIL — 405/404 на неизвестный маршрут `/role`.

- [ ] **Step 3: Вынести счёт «Наличные» в общий модуль**

Создать `api/app/cash.py`, перенеся туда тело `_get_or_create_cash` из `api/app/routers/imports.py`:

```python
"""Счёт «Наличные» — общий для импорта и для роли «снятие наличных»."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account

NAME = "Наличные"


async def get_or_create(s: AsyncSession) -> Account:
    """Ищем по имени без привязки к конкретному kind: seed заводит этот счёт с
    kind="cash", а фильтр kind="bank" его не находил и заводил второй одноимённый —
    снятия уходили в счёт-призрак. Копилки исключаем: одноимённая копилка живёт
    внутри банковского счёта и наличными не является."""
    accs = list(await s.scalars(select(Account).where(
        Account.name == NAME, Account.kind != "pocket")))
    if accs:
        return next((a for a in accs if a.kind == "cash"), accs[0])
    acc = Account(name=NAME, currency="EUR", kind="cash")
    s.add(acc)
    await s.flush()
    return acc
```

В `api/app/routers/imports.py` удалить функцию `_get_or_create_cash` целиком, добавить `from app import cash as cash_svc` к импортам и заменить единственный вызов `cash = await _get_or_create_cash(s)` на `cash = await cash_svc.get_or_create(s)`.

- [ ] **Step 4: Добавить схемы**

В `api/app/schemas.py`, рядом с `LinkDebtIn`:

```python
class TxRoleIn(BaseModel):
    role: str
    debt_id: uuid.UUID | None = None
    offsets_transaction_id: uuid.UUID | None = None
```

В класс `TxOut` добавить последним полем:

```python
    offsets_transaction_id: uuid.UUID | None = None
```

- [ ] **Step 5: Реализовать эндпоинты**

В `api/app/routers/transactions.py` дополнить импорты:

```python
from app import cash as cash_svc, tx_roles
from app.schemas import TxRoleIn
```

(`TxRoleIn` добавить в уже существующий импорт из `app.schemas`, отдельной строки не нужно.)

Добавить в конец файла:

```python
async def _clear_role(s: AsyncSession, tx: Transaction) -> None:
    """Возврат операции в regular. Парную запись удаляем только если она лежит на
    счёте «Наличные» — иначе можно снести ногу обычного перевода между счетами."""
    if tx.matched_transaction_id:
        pair = await s.get(Transaction, tx.matched_transaction_id)
        cash = await cash_svc.get_or_create(s)
        if pair and pair.account_id == cash.id:
            pair.matched_transaction_id = None
            tx.matched_transaction_id = None
            await s.flush()
            await s.delete(pair)
    tx.kind, tx.debt_id, tx.is_debt_issue = "regular", None, False
    tx.offsets_transaction_id = None


@router.post("/{tx_id}/role", response_model=TxOut)
async def set_role(
    tx_id: uuid.UUID, body: TxRoleIn, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    if body.role not in tx_roles.ROLES:
        raise HTTPException(400, "неизвестная роль операции")

    if body.role == "compensation":
        if not body.offsets_transaction_id:
            raise HTTPException(400, "нужна трата, которую гасит компенсация")
        anchor = await s.get(Transaction, body.offsets_transaction_id)
        if not anchor:
            raise HTTPException(404, "трата-якорь не найдена")
        err = tx_roles.check_compensation(
            same_tx=anchor.id == tx.id, anchor_kind=anchor.kind,
            anchor_amount_minor=anchor.amount_minor, amount_minor=tx.amount_minor,
            anchor_currency=anchor.currency, currency=tx.currency)
        if err:
            raise HTTPException(400, err)
        await _clear_role(s, tx)
        tx.kind = "compensation"
        tx.offsets_transaction_id = anchor.id
        # Категорию копируем с якоря: компенсация должна вычитаться ровно оттуда,
        # куда легла трата, и переживать удаление якоря.
        tx.category_id = anchor.category_id

    elif body.role == "debt_issue":
        if not body.debt_id:
            raise HTTPException(400, "нужен долг")
        debt = await s.get(Debt, body.debt_id)
        if not debt:
            raise HTTPException(404, "долг не найден")
        err = tx_roles.check_debt_issue(
            direction=debt.direction, amount_minor=tx.amount_minor,
            currency=tx.currency, debt_currency=debt.currency)
        if err:
            raise HTTPException(400, err)
        await _clear_role(s, tx)
        tx.kind, tx.debt_id, tx.is_debt_issue = "debt", debt.id, True

    else:  # cash
        err = tx_roles.check_cash(amount_minor=tx.amount_minor)
        if err:
            raise HTTPException(400, err)
        await _clear_role(s, tx)
        acc = await cash_svc.get_or_create(s)
        pair = Transaction(
            account_id=acc.id, amount_minor=-tx.amount_minor, currency=acc.currency,
            amount_base_minor=-tx.amount_base_minor, occurred_at=tx.occurred_at,
            booked_at=tx.booked_at, merchant="Снятие C24", note=tx.merchant,
            source="manual", status="confirmed", kind="transfer")
        s.add(pair)
        await s.flush()
        tx.kind = "transfer"
        tx.matched_transaction_id = pair.id
        pair.matched_transaction_id = tx.id

    await s.commit()
    await s.refresh(tx)
    return tx


@router.delete("/{tx_id}/role", response_model=TxOut)
async def unset_role(
    tx_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    await _clear_role(s, tx)
    await s.commit()
    await s.refresh(tx)
    return tx
```

- [ ] **Step 6: Разрешить компенсации только заметку в patch_tx**

В `api/app/routers/transactions.py` заменить строку

```python
    if tx.kind != "regular" and set(data) - {"category_id", "note"}:
```

на

```python
    if tx.kind == "compensation" and set(data) - {"note"}:
        raise HTTPException(400, "категорию компенсации ведёт трата-якорь")
    if tx.kind != "regular" and set(data) - {"category_id", "note"}:
```

- [ ] **Step 7: Убедиться, что тесты проходят**

Run: `cd api && uv run pytest tests/test_tx_roles_api.py -q`
Expected: PASS (8 passed).

Затем вся сюита — перенос `_get_or_create_cash` не должен ничего сломать:

Run: `cd api && uv run pytest -q`
Expected: PASS, ни одного упавшего.

- [ ] **Step 8: Коммит**

```bash
git add api/app/cash.py api/app/schemas.py api/app/routers/transactions.py api/app/routers/imports.py api/tests/test_tx_roles_api.py
git commit -m "feat(api): роли операций — долг, компенсация, наличные"
```

---

### Task 4: Компенсация уменьшает «потрачено»

**Files:**
- Modify: `api/app/routers/summary.py:47-49`
- Test: `api/tests/test_summary_roles.py`

**Interfaces:**
- Consumes: `Transaction.kind == "compensation"` (Task 1).

- [ ] **Step 1: Написать падающий тест**

Создать `api/tests/test_summary_roles.py`:

```python
from datetime import datetime, timezone

from app.models import Account, Transaction


async def _tx(session, acc, amount: int, **kw) -> Transaction:
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR",
        amount_base_minor=amount, occurred_at=datetime.now(timezone.utc),
        source="manual", **kw)
    session.add(t)
    await session.flush()
    return t


async def test_compensation_reduces_spent(client, session) -> None:
    """Клубный сценарий: 18 + 30 + 45 потрачено, 40 вернул друг → «потрачено» 53."""
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    anchor = await _tx(session, acc, -4500)
    await _tx(session, acc, -3000)
    await _tx(session, acc, -1800)
    await session.commit()

    spent = (await client.get("/summary")).json()["month"]["spent_base_minor"]
    assert spent == -9300

    comp = await _tx(session, acc, 4000)
    await session.commit()
    # пока это обычный приход — на «потрачено» не влияет
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -9300

    r = await client.post(f"/transactions/{comp.id}/role", json={
        "role": "compensation", "offsets_transaction_id": str(anchor.id)})
    assert r.status_code == 200
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -5300


async def test_plain_income_does_not_reduce_spent(client, session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    await _tx(session, acc, -5000)
    await _tx(session, acc, 20000)     # зарплата — не компенсация
    await session.commit()
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -5000
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_summary_roles.py -q`
Expected: FAIL — `assert -9300 == -5300` (компенсация пока не учитывается).

- [ ] **Step 3: Учесть компенсации в «потрачено»**

В `api/app/routers/summary.py` заменить

```python
    neg = case(
        (and_(Transaction.amount_base_minor < 0, Transaction.kind == "regular"),
         Transaction.amount_base_minor), else_=0)
```

на

```python
    # Компенсации (кто-то вернул мне долю за общую трату) — положительные, и они
    # гасят трату той же категории, поэтому идут в ту же сумму со своим знаком.
    neg = case(
        (and_(Transaction.amount_base_minor < 0, Transaction.kind == "regular"),
         Transaction.amount_base_minor),
        (Transaction.kind == "compensation", Transaction.amount_base_minor),
        else_=0)
```

- [ ] **Step 4: Убедиться, что тесты проходят**

Run: `cd api && uv run pytest tests/test_summary_roles.py tests/test_summary_api.py -q`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add api/app/routers/summary.py api/tests/test_summary_roles.py
git commit -m "feat(api): компенсации уменьшают «потрачено» за месяц"
```

---

### Task 5: Автоправило Kategorie=Bargeld и связка парных ног

**Files:**
- Modify: `api/app/c24_rules.py` (`is_atm`)
- Modify: `api/app/routers/imports.py` (вызов `is_atm`, связка `matched_transaction_id`)
- Test: `api/tests/test_c24_rules.py`, `api/tests/test_import_smart.py`

**Interfaces:**
- Consumes: `app.cash.get_or_create` (Task 3).
- Produces: `c24_rules.is_atm(transaktionstyp: str, kategorie: str = "") -> bool`.

- [ ] **Step 1: Написать падающие тесты**

В `api/tests/test_c24_rules.py` дописать:

```python
def test_is_atm_by_category() -> None:
    # C24 присылает вывод в наличные и под другим Transaktionstyp — опираемся
    # ещё и на категорию, иначе -300 «Abbuchung» уедет в обычные траты.
    assert is_atm("Abbuchung", "Bargeld")
    assert is_atm("Bargeldabhebung", "")
    assert not is_atm("Kartenzahlung", "Lebensmittel")
    assert not is_atm("Abbuchung", "")
```

В `api/tests/test_import_smart.py` дописать (константы `HEADER`, `_seed_c24`, `_file` уже есть в файле):

```python
CSV_CASH_BY_CATEGORY = HEADER + (
    'Abbuchung,15.08.2026,,"-300,00 €",Deutsche Bank,,,,,096,C24 Smartkonto,Bargeld,,\n'
)
CSV_CASH_DEPOSIT = HEADER + (
    'Bargeldeinzahlung,10.08.2026,,"120,00 €",C24,,,,,096,C24 Smartkonto,Bargeld,,\n'
)


async def test_abbuchung_with_bargeld_category_goes_to_cash(client, session):
    acc = await _seed_c24(session)
    cash = Account(name="Наличные", currency="EUR", kind="cash")
    session.add(cash)
    await session.commit()

    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV_CASH_BY_CATEGORY))
    assert r.status_code == 200
    cash_tx = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    assert len(cash_tx) == 1 and cash_tx[0].amount_minor == 30000
    src = (await session.scalars(select(Transaction).where(
        Transaction.account_id == acc.id))).first()
    assert src.kind == "transfer"
    # обе ноги связаны — иначе роль потом нечем снять
    assert cash_tx[0].matched_transaction_id == src.id
    assert src.matched_transaction_id == cash_tx[0].id


async def test_cash_deposit_pairs_with_opposite_sign(client, session):
    acc = await _seed_c24(session)
    cash = Account(name="Наличные", currency="EUR", kind="cash")
    session.add(cash)
    await session.commit()

    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV_CASH_DEPOSIT))
    assert r.status_code == 200
    cash_tx = list(await session.scalars(
        select(Transaction).where(Transaction.account_id == cash.id)))
    # деньги пришли на счёт из наличных → наличных стало меньше
    assert len(cash_tx) == 1 and cash_tx[0].amount_minor == -12000
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `cd api && uv run pytest tests/test_c24_rules.py tests/test_import_smart.py -q`
Expected: FAIL — `is_atm() takes 1 positional argument but 2 were given`.

- [ ] **Step 3: Расширить правило**

В `api/app/c24_rules.py` заменить `is_atm`:

```python
CASH_CATEGORY = "Bargeld"


def is_atm(transaktionstyp: str, kategorie: str = "") -> bool:
    """Вывод/внос наличных. C24 проводит его не только как Bargeldabhebung:
    снятие в чужом банкомате приходит как Abbuchung, поэтому смотрим ещё и на
    категорию — она у всех наличных операций одна."""
    return transaktionstyp == ATM_TYPE or kategorie.strip() == CASH_CATEGORY
```

Функцию `is_transfer` не трогаем — она вызывает `is_atm(transaktionstyp)` с одним аргументом, и значение по умолчанию это поддерживает. Но чтобы `Abbuchung/Bargeld` тоже не попадала в траты, в `api/app/routers/imports.py` заменить `_kind`:

```python
def _kind(row: C24Row) -> str:
    t = row.raw.get("Transaktionstyp", "")
    if c24_rules.is_atm(t, row.c24_category or ""):
        return "transfer"
    return "transfer" if c24_rules.is_transfer(t) else "regular"
```

- [ ] **Step 4: Передать категорию в отбор строк и связать ноги**

В `api/app/routers/imports.py`, в функции `commit`, заменить блок от `atm_rows = ...` до конца формирования `cash_values` на:

```python
    atm_rows = [r for r in rows
                if c24_rules.is_atm(r.raw.get("Transaktionstyp", ""), r.c24_category or "")]
    if atm_rows:
        cash = await cash_svc.get_or_create(s)
        for row in atm_rows:
            cash_values.append({
                "account_id": cash.id, "amount_minor": -row.amount_minor,  # −(−50)=+50
                "currency": "EUR", "amount_base_minor": -row.amount_minor,
                "occurred_at": _occurred_at(row), "booked_at": _booked_at(row),
                "merchant": "Снятие C24", "note": row.merchant,
                "category_id": None, "source": "csv_c24",
                "external_id": _fp(acc.id, row) + ":cash", "raw_payload": row.raw,
                "status": "confirmed", "kind": "transfer",
            })
```

И сразу после `inserted = len((await s.execute(stmt)).all())` — до `await s.commit()` — добавить связывание:

```python
    # Связываем ноги снятия взаимными ссылками: без них роль «наличные» потом
    # нечем снять — парную запись не найти.
    for row in atm_rows:
        src_fp = _fp(acc.id, row)
        src = (await s.scalars(select(Transaction).where(
            Transaction.external_id == src_fp))).first()
        pair = (await s.scalars(select(Transaction).where(
            Transaction.external_id == src_fp + ":cash"))).first()
        if src and pair:
            src.matched_transaction_id = pair.id
            pair.matched_transaction_id = src.id
```

- [ ] **Step 5: Убедиться, что тесты проходят**

Run: `cd api && uv run pytest tests/test_c24_rules.py tests/test_import_smart.py -q`
Expected: PASS.

Run: `cd api && uv run pytest -q`
Expected: PASS целиком.

- [ ] **Step 6: Коммит**

```bash
git add api/app/c24_rules.py api/app/routers/imports.py api/tests/test_c24_rules.py api/tests/test_import_smart.py
git commit -m "feat(import): наличные ловятся по Kategorie=Bargeld, ноги пары связаны"
```

---

### Task 6: «Пропустить» и роли в коммите импорта

**Files:**
- Modify: `api/app/routers/imports.py` (`_apply_overrides`, `commit`)
- Test: `api/tests/test_import_roles.py`

**Interfaces:**
- Consumes: `POST /transactions/{id}/role` семантика из Task 3 (тут та же логика, но применяется пакетно).
- Produces: в `overrides` понимаются поля `skip: bool`, `role: str`, `anchor_external_id: str`.

- [ ] **Step 1: Написать падающий тест**

Создать `api/tests/test_import_roles.py`:

```python
import io
import json

from sqlalchemy import select

from app.models import Account, Transaction

HEADER = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
)
CSV = HEADER + (
    'Kartenzahlung,02.08.2026,,"-45,00 €",Alte Kantine,,,,,096,C24 Smartkonto,Restaurant/ Café/ Bar,,\n'
    'Echtzeit-Überweisung,02.08.2026,,"40,00 €",Roman Antsupov,,,,,096,C24 Smartkonto,Weitere Einnahmen,,\n'
    'Echtzeit-Überweisung,01.08.2026,,"-150,00 €",Maria Gheorghita,,,,,096,C24 Smartkonto,Weitere Ausgaben,,\n'
)


def _file(csv: str):
    return {"file": ("t.csv", io.BytesIO(csv.encode()), "text/csv")}


async def _acc(session) -> Account:
    a = Account(name="C24", currency="EUR", kind="bank")
    session.add(a)
    await session.commit()
    return a


async def _extids(client, acc) -> dict[str, str]:
    p = (await client.post(f"/imports/c24/preview?account_id={acc.id}",
                           files=_file(CSV))).json()
    return {r["merchant"]: r["external_id"] for r in p["rows"]}


async def test_skip_excludes_row(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{"external_id": ids["Maria Gheorghita"], "skip": True}])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200 and r.json()["inserted"] == 2
    merchants = {t.merchant for t in await session.scalars(select(Transaction))}
    assert "Maria Gheorghita" not in merchants
    assert merchants == {"Alte Kantine", "Roman Antsupov"}


async def test_skip_survives_reimport(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{"external_id": ids["Maria Gheorghita"], "skip": True}])
    await client.post(f"/imports/c24/commit?account_id={acc.id}",
                      files=_file(CSV), data={"overrides": overrides})
    await client.post(f"/imports/c24/commit?account_id={acc.id}",
                      files=_file(CSV), data={"overrides": overrides})
    merchants = [t.merchant for t in await session.scalars(select(Transaction))]
    assert merchants.count("Alte Kantine") == 1
    assert "Maria Gheorghita" not in merchants


async def test_compensation_role_from_import(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    overrides = json.dumps([{
        "external_id": ids["Roman Antsupov"], "role": "compensation",
        "anchor_external_id": ids["Alte Kantine"],
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200

    comp = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Roman Antsupov"))).first()
    anchor = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Alte Kantine"))).first()
    assert comp.kind == "compensation"
    assert comp.offsets_transaction_id == anchor.id
    assert comp.category_id == anchor.category_id
    # «потрачено» = −45 + 40 = −5
    assert (await client.get("/summary")).json()["month"]["spent_base_minor"] == -500


async def test_bad_role_is_ignored_not_fatal(client, session) -> None:
    acc = await _acc(session)
    ids = await _extids(client, acc)
    # якорь — приход, компенсацией к нему цепляться нельзя: строка импортируется,
    # но роль не применяется, весь импорт из-за этого падать не должен
    overrides = json.dumps([{
        "external_id": ids["Roman Antsupov"], "role": "compensation",
        "anchor_external_id": ids["Roman Antsupov"],
    }])
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}",
                          files=_file(CSV), data={"overrides": overrides})
    assert r.status_code == 200
    comp = (await session.scalars(select(Transaction).where(
        Transaction.merchant == "Roman Antsupov"))).first()
    assert comp.kind == "regular"
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_import_roles.py -q`
Expected: FAIL — `inserted == 3` вместо 2 (skip не поддержан).

- [ ] **Step 3: Разобрать skip и роли из overrides**

В `api/app/routers/imports.py` заменить возврат `_apply_overrides` так, чтобы кроме категорий отдавать ещё два словаря. Целиком новая версия сигнатуры и хвоста функции:

```python
async def _apply_overrides(
    overrides_json: str, merchant_rules: dict, s: AsyncSession
) -> tuple[dict, set[str], dict]:
    """Применяет пользовательские категории. Возвращает
    ({external_id: category_id}, {external_id пропущенных}, {external_id: роль}).
    Роль — словарь {"role": ..., "anchor_external_id": ...}, применяется после
    вставки: до неё у операций ещё нет id."""
    by_extid: dict[str, uuid.UUID] = {}
    skipped: set[str] = set()
    roles: dict[str, dict] = {}
    for ov in json.loads(overrides_json or "[]"):
        extid = ov.get("external_id")
        if not extid:
            continue
        if ov.get("skip"):
            skipped.add(extid)
            continue
        if ov.get("role") in tx_roles.ROLES:
            roles[extid] = {"role": ov["role"],
                            "anchor_external_id": ov.get("anchor_external_id"),
                            "debt_id": ov.get("debt_id")}
        try:
            cat_id = uuid.UUID(ov["category_id"])
        except (KeyError, ValueError, TypeError):
            continue
        by_extid[extid] = cat_id
        if ov.get("learn") and ov.get("merchant"):
            cat = await s.get(Category, cat_id)
            if not cat:
                continue
            mn = c24_rules.norm_merchant(ov["merchant"])
            existing = (await s.scalars(
                select(MerchantRule).where(MerchantRule.merchant_norm == mn))).first()
            if existing:
                existing.category_id = cat_id
            else:
                s.add(MerchantRule(merchant_norm=mn, category_id=cat_id))
            merchant_rules[mn] = cat
    await s.flush()
    return by_extid, skipped, roles
```

Добавить к импортам файла `from app import tx_roles`.

- [ ] **Step 4: Применить skip и роли в commit**

В `api/app/routers/imports.py`, в функции `commit`:

Заменить строку распаковки:

```python
    override_by_extid, skipped_extids, role_by_extid = await _apply_overrides(
        overrides, merchant_rules, s)
```

В цикле формирования `values` сразу после вычисления `fp` добавить пропуск:

```python
        if fp in skipped_extids:
            continue
```

Отбор `atm_rows` тоже должен уважать пропуск — заменить его на:

```python
    atm_rows = [r for r in rows
                if c24_rules.is_atm(r.raw.get("Transaktionstyp", ""), r.c24_category or "")
                and _fp(acc.id, r) not in skipped_extids]
```

После связывания ног снятия (Task 5) и до `await s.commit()` добавить применение ролей:

```python
    # Роли — вторым проходом: до вставки у операций нет id, цеплять компенсацию не к чему.
    for extid, spec in role_by_extid.items():
        tx = (await s.scalars(select(Transaction).where(
            Transaction.external_id == extid))).first()
        if not tx:
            continue
        if spec["role"] == "compensation":
            anchor = (await s.scalars(select(Transaction).where(
                Transaction.external_id == spec["anchor_external_id"]))).first()
            if not anchor:
                continue
            if tx_roles.check_compensation(
                    same_tx=anchor.id == tx.id, anchor_kind=anchor.kind,
                    anchor_amount_minor=anchor.amount_minor, amount_minor=tx.amount_minor,
                    anchor_currency=anchor.currency, currency=tx.currency):
                # Некорректную разметку молча пропускаем: одна кривая строка не
                # должна валить импорт остальных трёхсот.
                continue
            tx.kind, tx.offsets_transaction_id = "compensation", anchor.id
            tx.category_id = anchor.category_id
        elif spec["role"] == "debt_issue" and spec.get("debt_id"):
            debt = await s.get(Debt, uuid.UUID(spec["debt_id"]))
            if not debt or tx_roles.check_debt_issue(
                    direction=debt.direction, amount_minor=tx.amount_minor,
                    currency=tx.currency, debt_currency=debt.currency):
                continue
            tx.kind, tx.debt_id, tx.is_debt_issue = "debt", debt.id, True
```

Добавить `Debt` в импорт моделей файла: `from app.models import Account, Category, Debt, MerchantRule, Transaction`.

Роль `cash` через импорт не применяем — её уже делает автоправило из Task 5.

- [ ] **Step 5: Убедиться, что тесты проходят**

Run: `cd api && uv run pytest tests/test_import_roles.py -q`
Expected: PASS (4 passed).

Run: `cd api && uv run pytest -q`
Expected: PASS целиком.

- [ ] **Step 6: Коммит**

```bash
git add api/app/routers/imports.py api/tests/test_import_roles.py
git commit -m "feat(import): «пропустить» и роли прямо в предпросмотре"
```

---

### Task 7: Категории «Уход за собой» и «Гадость»

**Files:**
- Modify: `api/app/seed.py` (список `CATEGORIES`)
- Test: `api/tests/test_seed.py`

- [ ] **Step 1: Написать падающий тест**

В `api/tests/test_seed.py` дописать:

```python
async def test_new_categories_present(session) -> None:
    from sqlalchemy import select

    from app.models import Category
    from app.seed import apply

    await apply(session)
    by_name = {c.name: c for c in await session.scalars(select(Category))}
    assert "Уход за собой" in by_name
    assert "Wellness & Beauty" in by_name["Уход за собой"].c24_names
    assert "Гадость" in by_name
    # своей категории в C24 нет — назначается вручную, дальше подхватит merchant_rule
    assert by_name["Гадость"].c24_names == []
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_seed.py -q`
Expected: FAIL — `assert 'Уход за собой' in {...}`.

- [ ] **Step 3: Добавить категории**

В `api/app/seed.py` в список `CATEGORIES` дописать две строки:

```python
    ("Уход за собой", "💈", ["Wellness & Beauty"]),
    ("Гадость", "🚬", []),
```

- [ ] **Step 4: Убедиться, что тест проходит**

Run: `cd api && uv run pytest tests/test_seed.py -q`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add api/app/seed.py api/tests/test_seed.py
git commit -m "feat(api): категории «Уход за собой» и «Гадость»"
```

---

### Task 8: Роли в модалке операции

**Files:**
- Modify: `web/src/api/client.ts` (тип `Tx`)
- Modify: `web/src/components/TxModal.tsx`

**Interfaces:**
- Consumes: `POST /transactions/{id}/role`, `DELETE /transactions/{id}/role` (Task 3).

- [ ] **Step 1: Расширить тип операции**

В `web/src/api/client.ts` в тип `Tx` добавить последним полем:

```typescript
  offsets_transaction_id: string | null;
```

- [ ] **Step 2: Добавить блок ролей в модалку**

В `web/src/components/TxModal.tsx` дополнить пропсы и состояние. Компонент получает список последних операций, чтобы было из чего выбирать якорь:

```typescript
export default function TxModal({ tx, accounts, cats, recent, debts, onClose, restricted }: {
  tx: Tx | null; accounts: AccountT[]; cats: CategoryT[];
  recent: Tx[]; debts: DebtT[]; onClose: () => void; restricted?: boolean;
}) {
```

Импорт типов дополнить: `import { api, type AccountT, type CategoryT, type DebtT, type Tx } from "../api/client";`

Рядом с остальными `useState` добавить:

```typescript
  const [anchorId, setAnchorId] = useState("");
  const [debtId, setDebtId] = useState("");
```

Рядом с мутацией `del` добавить:

```typescript
  const setRole = useMutation({
    mutationFn: (body: { role: string; offsets_transaction_id?: string; debt_id?: string }) =>
      api.post(`/transactions/${tx!.id}/role`, body),
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });
  const clearRole = useMutation({
    mutationFn: () => api.del(`/transactions/${tx!.id}/role`),
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });
  // Якорем может быть только трата в той же валюте; сама операция в список не идёт.
  const anchors = recent.filter(t => t.amount_minor < 0 && t.currency === tx?.currency && t.id !== tx?.id);
  const hasRole = !!tx && tx.kind !== "regular";
```

Перед блоком с кнопками (`<div className="mt-1 flex gap-2">`) вставить:

```tsx
          {tx && (
            <div className="mt-1 rounded-lg border border-line p-3">
              <div className="mb-2 text-xs font-medium text-dim">Это не моя трата</div>
              {hasRole ? (
                <div className="flex items-center gap-2">
                  <span className="text-sm">
                    {tx.kind === "compensation" ? "Компенсация" : tx.kind === "debt" ? "Долговая операция" : "Перевод"}
                  </span>
                  <button className="ml-auto rounded-lg border border-line px-3 py-1.5 text-xs text-dim"
                    disabled={clearRole.isPending} onClick={() => clearRole.mutate()}>Снять</button>
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  {tx.amount_minor > 0 && anchors.length > 0 && (
                    <div className="flex gap-2">
                      <select className={`${field} text-xs`} value={anchorId} onChange={e => setAnchorId(e.target.value)}>
                        <option value="">компенсация за трату…</option>
                        {anchors.map(a => (
                          <option key={a.id} value={a.id}>
                            {a.occurred_at.slice(5, 10)} · {a.merchant} · {formatMinor(a.amount_minor, a.currency)}
                          </option>
                        ))}
                      </select>
                      <button className="shrink-0 rounded-lg border border-accent/40 px-3 py-1.5 text-xs text-accent disabled:opacity-40"
                        disabled={!anchorId || setRole.isPending}
                        onClick={() => setRole.mutate({ role: "compensation", offsets_transaction_id: anchorId })}>ОК</button>
                    </div>
                  )}
                  {debts.length > 0 && (
                    <div className="flex gap-2">
                      <select className={`${field} text-xs`} value={debtId} onChange={e => setDebtId(e.target.value)}>
                        <option value="">выдача долга…</option>
                        {debts.map(d => <option key={d.id} value={d.id}>{d.counterparty}</option>)}
                      </select>
                      <button className="shrink-0 rounded-lg border border-accent/40 px-3 py-1.5 text-xs text-accent disabled:opacity-40"
                        disabled={!debtId || setRole.isPending}
                        onClick={() => setRole.mutate({ role: "debt_issue", debt_id: debtId })}>ОК</button>
                    </div>
                  )}
                  <button className="self-start rounded-lg border border-line px-3 py-1.5 text-xs text-dim disabled:opacity-40"
                    disabled={setRole.isPending} onClick={() => setRole.mutate({ role: "cash" })}>
                    Это снятие наличных
                  </button>
                </div>
              )}
            </div>
          )}
```

Добавить импорт `formatMinor`: `import { formatMinor, parseAmountInput } from "../lib/money";`

- [ ] **Step 3: Передать новые пропсы из списка операций**

В `web/src/pages/Transactions.tsx` дополнить импорт типов:

```typescript
import { api, type AccountT, type CategoryT, type DebtT, type Tx } from "../api/client";
```

После строки с `const cats = useQuery(...)` добавить загрузку долгов:

```typescript
  const debts = useQuery({ queryKey: ["debts"], queryFn: () => api.get<DebtT[]>("/debts") });
```

Заменить вызов модалки:

```tsx
        <TxModal tx={modal === "new" ? null : modal} accounts={accounts.data ?? []}
          cats={cats.data ?? []} recent={txs.data ?? []}
          debts={(debts.data ?? []).filter(d => d.status === "open")}
          onClose={() => setModal(null)}
          restricted={modal !== "new" && modal.kind !== "regular"} />
```

`txs.data` — операции текущего месяца, они же и есть кандидаты в якоря: компенсация почти всегда приходит вскоре после траты.

- [ ] **Step 4: Проверить гейты**

Run: `cd web && npm run build && npm test && npm run lint`
Expected: сборка и тесты зелёные, ошибок линта нет.

- [ ] **Step 5: Коммит**

```bash
git add web/src/api/client.ts web/src/components/TxModal.tsx web/src/pages/Transactions.tsx
git commit -m "feat(web): роли операций в модалке"
```

---

### Task 9: Роль и «пропустить» в предпросмотре импорта

**Files:**
- Modify: `web/src/pages/ImportC24.tsx`

Разметка (`skip`, якорь) — чисто клиентское состояние, новых полей от сервера не нужно, `client.ts` эта задача не трогает.

**Interfaces:**
- Consumes: поля `skip`, `role`, `anchor_external_id` в `overrides` (Task 6).

- [ ] **Step 1: Добавить состояние разметки**

В `web/src/pages/ImportC24.tsx` рядом с `catChoice` добавить:

```typescript
  const [skipped, setSkipped] = useState<Set<string>>(new Set());        // external_id
  const [anchorOf, setAnchorOf] = useState<Record<string, string>>({});  // external_id → external_id якоря
```

Сброс в `onSuccess` предпросмотра и коммита дополнить: `setSkipped(new Set()); setAnchorOf({});`

- [ ] **Step 2: Отправлять разметку в commit**

В `doCommit` заменить сборку `overrides` на:

```typescript
      const rowByExtid = new Map((preview?.rows ?? []).map(r => [r.external_id ?? "", r]));
      const touched = new Set([
        ...Object.keys(catChoice), ...Object.keys(anchorOf), ...skipped,
      ].filter(Boolean));
      const overrides = [...touched].map(extid => {
        const r = rowByExtid.get(extid);
        const catId = catChoice[extid];
        return {
          external_id: extid,
          skip: skipped.has(extid) || undefined,
          category_id: catId || undefined,
          merchant: catId ? r?.merchant : undefined,
          learn: catId ? !r?.ask_always : undefined,
          role: anchorOf[extid] ? "compensation" : undefined,
          anchor_external_id: anchorOf[extid] || undefined,
        };
      });
```

- [ ] **Step 3: Добавить элементы в строку предпросмотра**

В разметке строки, сразу после `<select>` категории, вставить выбор якоря (только для приходов) и кнопку пропуска:

```tsx
                {r.amount_minor > 0 && (
                  <select className="w-full rounded-lg border border-line bg-srf2 px-2 py-1.5 text-xs sm:w-44"
                    value={anchorOf[r.external_id ?? ""] ?? ""}
                    onChange={e => setAnchorOf(a => ({ ...a, [r.external_id ?? ""]: e.target.value }))}>
                    <option value="">не компенсация</option>
                    {preview.rows
                      .filter(a => a.amount_minor < 0 && a.external_id)
                      .map(a => (
                        <option key={a.external_id} value={a.external_id ?? ""}>
                          {a.booked.slice(5)} · {a.merchant} · {formatMinor(a.amount_minor, currency)}
                        </option>
                      ))}
                  </select>
                )}
                <button
                  className={`shrink-0 rounded-lg border px-2 py-1.5 text-xs ${
                    skipped.has(r.external_id ?? "") ? "border-neg/50 text-neg" : "border-line text-dim"}`}
                  onClick={() => setSkipped(s => {
                    const next = new Set(s);
                    const id = r.external_id ?? "";
                    if (next.has(id)) next.delete(id); else next.add(id);
                    return next;
                  })}>
                  {skipped.has(r.external_id ?? "") ? "пропущено" : "пропустить"}
                </button>
```

Пропущенную строку показывать приглушённой — в `className` внешнего `div` строки заменить условие непрозрачности на:

```tsx
              className={`flex flex-wrap items-center gap-2 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0 ${r.duplicate || skipped.has(r.external_id ?? "") ? "opacity-40" : ""}`}
```

- [ ] **Step 4: Поправить счётчик на кнопке импорта**

Заменить подпись кнопки на:

```tsx
            {doCommit.isPending ? "Загрузка…" : `Импортировать ${preview.total - preview.duplicates - skipped.size}`}
```

- [ ] **Step 5: Уточнить подпись выбора счёта**

Заменить `<select>` счёта, добавив над ним пояснение (пользователь думал, что импорт идёт по одному счёту за раз):

```tsx
        <label className="text-xs text-dim">
          Основной счёт файла — копилки из него разнесутся сами
          <select className="mt-1 w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm" value={accId} onChange={e => setAccountId(e.target.value)}>
            {accounts.data?.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
          </select>
        </label>
```

- [ ] **Step 6: Проверить гейты**

Run: `cd web && npm run build && npm test && npm run lint`
Expected: зелено.

- [ ] **Step 7: Коммит**

```bash
git add web/src/pages/ImportC24.tsx
git commit -m "feat(web): роль и «пропустить» в предпросмотре импорта"
```

---

### Task 10: Гейты, проверка в браузере, деплой

**Files:** нет новых.

- [ ] **Step 1: Полные гейты**

```bash
cd api && uv run pytest -q
cd ../web && npm test && npm run build && npm run lint
```

Expected: api зелёный целиком; web — тесты зелёные, сборка проходит, ошибок линта нет.

- [ ] **Step 2: Проверить сценарии вживую на 390px**

Поднять окружение:

```bash
docker compose up -d db
cd api && uv run alembic upgrade head && uv run python -m app.seed
HASH=$(uv run python -m app.auth hash devpass | tail -1)
COOKIE_SECURE=false APP_USER=ruslan APP_PASSWORD_HASH="$HASH" \
  uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 &
cd ../web && npm run dev
```

Логин в браузере: `ruslan` / `devpass`.

Проверить в браузере при ширине 390px, в теме Aurora:
1. Импорт файла `.context/attachments/ZSVMLq/Transaktionen (1).csv` — предпросмотр открывается, строк 293.
2. У строки `Maria Gheorghita −150,00 €` нажать «пропустить» — счётчик на кнопке уменьшается на 1.
3. У строки `Roman Antsupov +40,00 €` выбрать якорем `Alte Kantine −45,00 €`.
4. Импортировать. Проверить: Марии в списке операций нет; у Романа роль «Компенсация»; «потрачено» уменьшилось на 40 € относительно суммы трат.
5. `Abbuchung Deutsche Bank −300,00 €` — на счёте «Наличные» появилось +300 €, счёт «Наличные» в списке один.
6. В модалке любой траты появился блок «Это не моя трата»; роль ставится и снимается.

- [ ] **Step 3: Деплой**

```bash
git push origin HEAD:main
ssh forge-oracle@136.67.120.50 'cd ~/forge && ./scripts/deploy.sh'
```

`deploy.sh` сам применит миграцию `0009`.

- [ ] **Step 4: Проверить прод**

```bash
curl -s https://ruslan-forge.duckdns.org/api/health
ssh forge-oracle@136.67.120.50 "cd ~/forge && docker compose -f docker-compose.prod.yml exec -T api uv run alembic current"
```

Expected: `{"status":"ok"}` и `0009 (head)`.

Категории приезжают только через `seed` — выполнить на проде:

```bash
ssh forge-oracle@136.67.120.50 "cd ~/forge && docker compose -f docker-compose.prod.yml exec -T api uv run python -m app.seed"
```

Проверить, что «Уход за собой» и «Гадость» появились в списке категорий приложения.
