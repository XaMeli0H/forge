# Срез 1 «Финансы» — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Работающая финансовая система: импорт CSV из C24 с дедупликацией, ручной ввод, категории, мультивалютность EUR/UAH, тёмная оболочка «живая шторка», всё в Docker на Mac.

**Architecture:** Монорепо `api/` (FastAPI + SQLAlchemy async + Alembic + Postgres) и `web/` (React + Vite + TS + Tailwind v4), поднимается `docker compose up`. Деньги — целые минорные единицы; курс фиксируется в момент записи (НБУ для UAH); дедуп — sha256-отпечаток строки выписки + уникальный индекс.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2 (asyncpg), Alembic, pytest; React 19, Vite, TypeScript, Tailwind CSS v4, TanStack Query, vitest; PostgreSQL 16; Docker Compose.

**Процесс:** пользователь учится — в каждой задаче секция «🎓 Зачем» объясняет решение. Решения с компромиссами, не зафиксированные спекой, выносятся пользователю до реализации.

## Global Constraints

- Спека: `docs/superpowers/specs/2026-07-29-finance-first-slice-design.md` — источник истины.
- Деньги только целыми (`amount_minor`); float для денег запрещён везде, включая фронт.
- Базовая валюта EUR; `fx_rate` = единиц валюты за 1 EUR, фиксируется на дату операции, никогда не пересчитывается.
- Токены темы (точные): фон `#0e1013`, поверхности `#14171b` / `#1a1e23`, линии `#232930`, текст `#dde2e7`, приглушённый `#848c95`, акцент `#8fc5a8`, отрицательное `#e09088`; цифры `tabular-nums`; чистый белый запрещён.
- UI-строки на русском. Расход < 0, доход > 0 — везде.
- CSV C24: разделитель `;`, десятичная запятая, даты `DD.MM.YYYY`, кодировка utf-8 с fallback latin-1.
- Компоуз-порты: db `5433→5432`, api `8000`, web `5173`.
- Коммит после каждой задачи; сообщения `feat:/test:/chore:` + `Co-Authored-By: Claude <noreply@anthropic.com>`.

---

## Файловая структура среза (карта)

```
finance/
├─ docker-compose.yml           # db + api + web
├─ .env.example
├─ README.md                    # запуск, Tailscale, импорт
├─ api/
│  ├─ Dockerfile
│  ├─ pyproject.toml
│  ├─ alembic.ini  / alembic/
│  ├─ app/
│  │  ├─ main.py                # приложение, CORS, роутеры
│  │  ├─ config.py              # pydantic-settings
│  │  ├─ db.py                  # движок, сессии, Base, get_session
│  │  ├─ models.py              # Account, Category, Transaction
│  │  ├─ schemas.py             # pydantic-схемы API
│  │  ├─ money.py               # чистая ф-ция: "1.234,56" → минорные
│  │  ├─ dedupe.py              # чистая ф-ция: отпечаток строки
│  │  ├─ fx.py                  # курс НБУ + кеш; to_eur_minor()
│  │  ├─ c24.py                 # парсер CSV C24
│  │  ├─ seed.py                # стартовые счета/категории (идемпотентно)
│  │  └─ routers/{accounts,categories,transactions,imports,summary}.py
│  └─ tests/                    # pytest; conftest с тестовой БД
│     └─ fixtures/c24_sample.csv
└─ web/
   ├─ Dockerfile
   ├─ index.html / vite.config.ts / package.json / tsconfig.json
   ├─ public/ (manifest + иконки — задача 14)
   └─ src/
      ├─ main.tsx  App.tsx  theme.css
      ├─ api/client.ts          # типизированный fetch к /api
      ├─ lib/money.ts  lib/dates.ts   (+ .test.ts)
      ├─ components/{Layout,Sidebar,BottomNav,TransactionRow,TxModal}.tsx
      └─ pages/{Pult,Transactions,Accounts,ImportC24}.tsx
```

---

### Task 1: Скелет API + Docker Compose + health

**Files:**
- Create: `docker-compose.yml`, `.env.example`, `api/Dockerfile`, `api/pyproject.toml`, `api/app/{__init__,main,config}.py`, `api/tests/{__init__,test_health}.py`

**Interfaces:**
- Produces: `app.main:app` (FastAPI), `app.config.settings` (`database_url`, `cors_origins`), эндпоинт `GET /health → {"status":"ok"}`.

🎓 **Зачем:** контейнеры с первого дня — чтобы «переезд на сервер» потом был копированием compose-файла, а не проектом. Health-эндпоинт — первая привычка observability: живо ли оно, проверяется одной строкой.

- [ ] **Step 1: pyproject и структура**

`api/pyproject.toml`:
```toml
[project]
name = "finance-api"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",
  "sqlalchemy[asyncio]>=2.0.30",
  "asyncpg>=0.29",
  "alembic>=1.13",
  "pydantic-settings>=2.2",
  "httpx>=0.27",
  "python-multipart>=0.0.9",
]

[dependency-groups]
dev = ["pytest>=8.2", "pytest-asyncio>=0.24"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

`api/app/config.py`:
```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://finance:finance@localhost:5433/finance"
    cors_origins: list[str] = ["http://localhost:5173"]


settings = Settings()
```

`api/app/main.py`:
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(title="Forge Finance API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
```

- [ ] **Step 2: Падающий тест**

`api/tests/test_health.py`:
```python
import httpx

from app.main import app


async def test_health() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
```

Run: `cd api && uv sync && uv run pytest -q` — сначала закомментируй `@app.get("/health")`-блок, увидь FAIL (404), верни блок.

- [ ] **Step 3: Тест зелёный**

Run: `uv run pytest -q` → `1 passed`.

- [ ] **Step 4: Docker**

`api/Dockerfile`:
```dockerfile
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /srv/api
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev || uv sync --no-dev
COPY . .
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

`docker-compose.yml` (в корне):
```yaml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: finance
      POSTGRES_PASSWORD: finance
      POSTGRES_DB: finance
    ports: ["5433:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U finance"]
      interval: 3s
      retries: 10
  api:
    build: ./api
    environment:
      DATABASE_URL: postgresql+asyncpg://finance:finance@db:5432/finance
    ports: ["8000:8000"]
    volumes: ["./api:/srv/api"]
    depends_on:
      db: {condition: service_healthy}

volumes:
  pgdata:
```

`.env.example`:
```
DATABASE_URL=postgresql+asyncpg://finance:finance@localhost:5433/finance
```

Run: `docker compose up -d --build && curl -s localhost:8000/health`
Expected: `{"status":"ok"}`

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: скелет api + compose (db, health)"
```

---

### Task 2: money.py — разбор немецких сумм

**Files:**
- Create: `api/app/money.py`, `api/tests/test_money.py`

**Interfaces:**
- Produces: `parse_amount_minor(text: str) -> int` — `"1.234,56"→123456`, `"-34,90"→-3490`, `"12"→1200`; ValueError на мусор.

🎓 **Зачем:** float теряет центы (`0.1+0.2≠0.3`) — за тысячу операций баланс разъедется с банком. Целые центы — отраслевой стандарт. Немецкий формат (точка — тысячи, запятая — десятичные) приходит из CSV C24.

- [ ] **Step 1: Падающие тесты**

`api/tests/test_money.py`:
```python
import pytest

from app.money import parse_amount_minor


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.234,56", 123456),
        ("-34,90", -3490),
        ("0,05", 5),
        ("12", 1200),
        ("−12,00", -1200),   # юникодный минус U+2212 из некоторых выгрузок
        (" 3.200,00 ", 320000),
    ],
)
def test_parse_ok(text: str, expected: int) -> None:
    assert parse_amount_minor(text) == expected


@pytest.mark.parametrize("bad", ["", "abc", "12,3,4", "1..2"])
def test_parse_fail(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_amount_minor(bad)
```

Run: `uv run pytest tests/test_money.py -q` → FAIL (ModuleNotFoundError).

- [ ] **Step 2: Реализация**

`api/app/money.py`:
```python
import re

_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d{1,2})?$|^-?\d+(,\d{1,2})?$")


def parse_amount_minor(text: str) -> int:
    """Немецкий денежный формат → минорные единицы (центы/копейки)."""
    s = text.strip().replace("−", "-").replace("\xa0", "")
    if not _RE.match(s):
        raise ValueError(f"не денежная строка: {text!r}")
    s = s.replace(".", "").replace(",", ".")
    whole, _, frac = s.partition(".")
    frac = (frac + "00")[:2]
    sign = -1 if whole.startswith("-") else 1
    return sign * (abs(int(whole)) * 100 + int(frac))
```

- [ ] **Step 3: Зелёные** — `uv run pytest tests/test_money.py -q` → `10 passed`.

- [ ] **Step 4: Commit** — `git add -A && git commit -m "feat: parse_amount_minor — немецкие суммы в минорные единицы"`

---

### Task 3: Модели, Alembic-миграция, сид

**Files:**
- Create: `api/app/db.py`, `api/app/models.py`, `api/app/seed.py`, `api/alembic.ini`, `api/alembic/env.py`, `api/alembic/versions/0001_initial.py`, `api/tests/conftest.py`, `api/tests/test_models.py`

**Interfaces:**
- Produces: `db.Base`, `db.get_session()` (FastAPI-dependency), модели `Account(id,name,currency,kind,is_active)`, `Category(id,name,icon,parent_id,c24_names)`, `Transaction(id,account_id,amount_minor,currency,amount_base_minor,fx_rate,occurred_at,booked_at,merchant,note,category_id,source,external_id,raw_payload,status,matched_transaction_id)`; уникальный индекс `uq_tx_account_external (account_id, external_id)`; `seed.run()` идемпотентен.
- Тестовая инфраструктура: `conftest.py` даёт фикстуры `session` (чистая БД на тест) и `client` (httpx с переопределённой сессией).

🎓 **Зачем:** Alembic с первого дня — таблицы будут жить с твоими данными, «пересоздать БД» перестанет быть вариантом уже через неделю. Уникальный индекс — это дедуп на уровне БД: приложение может ошибиться, констрейнт — нет.

- [ ] **Step 1: db.py и models.py**

`api/app/db.py`:
```python
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(settings.database_url)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
```

`api/app/models.py`:
```python
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(Text, default="bank")
    is_active: Mapped[bool] = mapped_column(default=True)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(Text, default="")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    c24_names: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("account_id", "external_id", name="uq_tx_account_external"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    amount_base_minor: Mapped[int] = mapped_column(BigInteger)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=Decimal(1))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merchant: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    source: Mapped[str] = mapped_column(Text)          # csv_c24 | manual
    external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="confirmed")
    matched_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id"), nullable=True
    )
```

- [ ] **Step 2: Alembic**

```bash
cd api && uv run alembic init -t async alembic
```
В `alembic/env.py` замени блоки конфигурации:
```python
from app.config import settings
from app.db import Base
from app import models  # noqa: F401 — регистрирует таблицы

config.set_main_option("sqlalchemy.url", settings.database_url)
target_metadata = Base.metadata
```
Сгенерируй и проверь миграцию:
```bash
uv run alembic revision --autogenerate -m "initial"
uv run alembic upgrade head
```
Expected: в файле ревизии три `op.create_table` + уникальный констрейнт; `upgrade head` без ошибок (нужен `docker compose up -d db`).

- [ ] **Step 3: Сид**

`api/app/seed.py`:
```python
"""Стартовые данные. Идемпотентно: существующие (по имени) не трогает."""
import asyncio

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Account, Category

ACCOUNTS = [("C24", "EUR", "bank"), ("Монобанк", "UAH", "bank"), ("Наличные", "EUR", "cash")]
CATEGORIES: list[tuple[str, str, list[str]]] = [
    ("Продукты", "🛒", ["Lebensmittel", "Supermarkt", "Drogerie"]),
    ("Транспорт", "🚕", ["Transport", "Mobilität", "Auto", "Tanken"]),
    ("Жильё", "🏠", ["Wohnen", "Miete", "Nebenkosten", "Strom"]),
    ("Подписки", "🔁", ["Abonnements", "Abo", "Streaming"]),
    ("Кафе и рестораны", "🍽", ["Gastronomie", "Restaurant", "Café"]),
    ("Здоровье", "🩺", ["Gesundheit", "Apotheke", "Arzt"]),
    ("Развлечения", "🎬", ["Freizeit", "Unterhaltung", "Entertainment"]),
    ("Покупки", "🛍", ["Shopping", "Einkaufen", "Kleidung", "Elektronik"]),
    ("Доход", "💼", ["Gehalt", "Einkommen", "Gutschrift"]),
    ("Переводы", "↔️", ["Überweisung", "Umbuchung", "Transfer"]),
    ("Прочее", "▫️", []),
]


async def run() -> None:
    async with SessionLocal() as s:
        for name, cur, kind in ACCOUNTS:
            if not await s.scalar(select(Account).where(Account.name == name)):
                s.add(Account(name=name, currency=cur, kind=kind))
        for name, icon, c24 in CATEGORIES:
            if not await s.scalar(select(Category).where(Category.name == name)):
                s.add(Category(name=name, icon=icon, c24_names=c24))
        await s.commit()


if __name__ == "__main__":
    asyncio.run(run())
```

- [ ] **Step 4: Тестовая инфраструктура + тест**

`api/tests/conftest.py`:
```python
import os
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db import Base, get_session
from app.main import app

TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://finance:finance@localhost:5433/finance_test",
)
ADMIN_URL = TEST_URL.rsplit("/", 1)[0] + "/postgres"


@pytest.fixture(scope="session", autouse=True)
async def _create_db() -> None:
    admin = create_async_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    async with admin.connect() as c:
        exists = await c.exec_driver_sql(
            "select 1 from pg_database where datname='finance_test'"
        )
        if not exists.scalar():
            await c.exec_driver_sql("create database finance_test")
    await admin.dispose()


@pytest.fixture
async def session() -> AsyncIterator:
    engine = create_async_engine(TEST_URL)
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


@pytest.fixture
async def client(session) -> AsyncIterator[httpx.AsyncClient]:
    app.dependency_overrides[get_session] = lambda: session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()
```

`api/tests/test_models.py`:
```python
from sqlalchemy import select

from app.models import Account, Transaction


async def test_tables_and_unique(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()

    t = dict(
        account_id=acc.id, amount_minor=-3490, currency="EUR",
        amount_base_minor=-3490, occurred_at="2026-07-29T12:00:00+00:00",
        source="csv_c24", external_id="fp1",
    )
    session.add(Transaction(**t))
    await session.flush()
    session.add(Transaction(**t))
    import pytest
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        await session.flush()
```

Run: `uv run pytest tests/test_models.py -q` → FAIL до создания файлов, затем PASS.

- [ ] **Step 5: Сид на живой БД** — `uv run python -m app.seed && uv run python -m app.seed` (дважды!), затем `docker compose exec db psql -U finance -c "select count(*) from accounts"` → `3` (идемпотентность).

- [ ] **Step 6: Commit** — `git add -A && git commit -m "feat: модели, alembic 0001, сид счетов и категорий"`

---

### Task 4: dedupe.py — отпечаток строки

**Files:**
- Create: `api/app/dedupe.py`, `api/tests/test_dedupe.py`

**Interfaces:**
- Produces: `fingerprint(account_id: str, booked: str, amount_minor: int, merchant: str, purpose: str) -> str` (hex sha256); нормализует регистр и пробелы.

🎓 **Зачем:** в CSV C24 нет ID транзакции, значит «та же самая строка» определяется содержимым. Нормализация (регистр, пробелы) — чтобы косметические различия выгрузок не рождали дубли.

- [ ] **Step 1: Падающий тест**

`api/tests/test_dedupe.py`:
```python
from app.dedupe import fingerprint


def test_stable_and_normalized() -> None:
    a = fingerprint("acc1", "2026-07-29", -3490, "REWE Markt", "Einkauf Danke")
    b = fingerprint("acc1", "2026-07-29", -3490, "  rewe   markt ", "einkauf danke")
    assert a == b
    assert len(a) == 64


def test_differs() -> None:
    a = fingerprint("acc1", "2026-07-29", -3490, "REWE", "x")
    assert a != fingerprint("acc1", "2026-07-29", -3491, "REWE", "x")
    assert a != fingerprint("acc2", "2026-07-29", -3490, "REWE", "x")
```

- [ ] **Step 2: Реализация**

`api/app/dedupe.py`:
```python
import hashlib
import re

_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s.strip().lower())


def fingerprint(account_id: str, booked: str, amount_minor: int, merchant: str, purpose: str) -> str:
    raw = "|".join([str(account_id), booked, str(amount_minor), _norm(merchant), _norm(purpose)])
    return hashlib.sha256(raw.encode()).hexdigest()
```

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_dedupe.py -q`; `git add -A && git commit -m "feat: отпечаток строки выписки для дедупликации"`

---

### Task 5: fx.py — курс НБУ с кешем

**Files:**
- Create: `api/app/fx.py`, `api/tests/test_fx.py`

**Interfaces:**
- Produces: `async to_eur_minor(amount_minor: int, currency: str, on: date) -> tuple[int, Decimal]` — возврат `(base_minor, rate)`, где rate = единиц валюты за 1 EUR (EUR → `(amount, 1)`); `FxUnavailable(Exception)`. Внутренний `_fetch_uah_per_eur(d: date) -> Decimal` (мокается в тестах); кеш в памяти по `(currency, date)`.

🎓 **Зачем:** ЕЦБ не публикует гривну, поэтому источник курса — API НБУ (официальный, бесплатный, без ключа). Кеш в памяти достаточен: курс за прошедшую дату не меняется. Round half-up через Decimal — банковское округление без сюрпризов двоичной арифметики.

- [ ] **Step 1: Падающие тесты**

`api/tests/test_fx.py`:
```python
from datetime import date
from decimal import Decimal

import pytest

from app import fx


async def test_eur_passthrough() -> None:
    assert await fx.to_eur_minor(-3490, "EUR", date(2026, 7, 29)) == (-3490, Decimal(1))


async def test_uah_converts_and_caches(monkeypatch) -> None:
    calls = 0

    async def fake(d: date) -> Decimal:
        nonlocal calls
        calls += 1
        return Decimal("45.00")

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()
    base, rate = await fx.to_eur_minor(-45000, "UAH", date(2026, 7, 29))
    assert (base, rate) == (-1000, Decimal("45.00"))   # 450 грн / 45 = 10 €
    await fx.to_eur_minor(-900, "UAH", date(2026, 7, 29))
    assert calls == 1                                   # второй раз — из кеша


async def test_unavailable(monkeypatch) -> None:
    async def boom(d: date) -> Decimal:
        raise fx.FxUnavailable("нет сети")

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", boom)
    fx._cache.clear()
    with pytest.raises(fx.FxUnavailable):
        await fx.to_eur_minor(-100, "UAH", date(2026, 7, 29))
```

- [ ] **Step 2: Реализация**

`api/app/fx.py`:
```python
"""Курсы валют. База — EUR. rate = единиц валюты за 1 EUR."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import httpx

_cache: dict[tuple[str, date], Decimal] = {}

NBU_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"


class FxUnavailable(Exception):
    pass


async def _fetch_uah_per_eur(d: date) -> Decimal:
    params = {"valcode": "EUR", "date": d.strftime("%Y%m%d"), "json": ""}
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(NBU_URL, params=params)
            r.raise_for_status()
            data = r.json()
        return Decimal(str(data[0]["rate"]))
    except (httpx.HTTPError, KeyError, IndexError) as e:  # noqa: PERF203
        raise FxUnavailable(f"НБУ недоступен: {e}") from e


async def to_eur_minor(amount_minor: int, currency: str, on: date) -> tuple[int, Decimal]:
    if currency == "EUR":
        return amount_minor, Decimal(1)
    if currency != "UAH":
        raise FxUnavailable(f"валюта {currency} не поддерживается в срезе 1")
    key = (currency, on)
    if key not in _cache:
        _cache[key] = await _fetch_uah_per_eur(on)
    rate = _cache[key]
    base = (Decimal(amount_minor) / rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(base), rate
```

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_fx.py -q`; `git commit -am "feat: конвертация в EUR по курсу НБУ с кешем"`

---

### Task 6: c24.py — парсер CSV

**Files:**
- Create: `api/app/c24.py`, `api/tests/test_c24.py`, `api/tests/fixtures/c24_sample.csv`

**Interfaces:**
- Produces: `parse_c24_csv(data: bytes) -> list[C24Row]`; `@dataclass C24Row(booked: date, amount_minor: int, merchant: str, purpose: str, c24_category: str | None, raw: dict[str, str])`; `C24ParseError(ValueError)` с перечнем найденных колонок.

🎓 **Зачем:** формат чужой и недокументированный — поэтому маппинг колонок вынесен в одну константу с алиасами (правится в одном месте), а неизвестный заголовок падает громко со списком того, что нашли, вместо тихого мусора в БД. `raw` сохраняем целиком → в `raw_payload` (страховка спеки §4).

- [ ] **Step 0: Реальная выписка.** Спроси у пользователя свежий CSV-экспорт C24 (Transaktionen → export). Если файл дал: положи 5–6 обезличенных строк (замени имена/IBAN) в фикстуру и поправь `ALIASES` под реальные заголовки. Если нет — используй фикстуру ниже (по документации C24), пометь в README, что первый реальный импорт может потребовать правки `ALIASES`.

- [ ] **Step 1: Фикстура и падающий тест**

`api/tests/fixtures/c24_sample.csv`:
```csv
Buchungsart;Buchungstag;Betrag;Empfänger;IBAN;Verwendungszweck;Kategorie;Unterkategorie
Lastschrift;29.07.2026;-34,90;REWE Markt GmbH;DE89370400440532013000;Einkauf Danke;Lebensmittel;Supermarkt
Lastschrift;29.07.2026;-12,99;Netflix International;LU280010001;Abo 7/2026;Abonnements;Streaming
Gutschrift;28.07.2026;3.200,00;ACME GmbH;DE02120300000000202051;Gehalt Juli;Gehalt;
Lastschrift;27.07.2026;-22,10;Lidl sagt Danke;DE44500105175407324931;Einkauf;Lebensmittel;Discounter
Überweisung;26.07.2026;-850,00;Vermieter Meier;DE12500105170648489890;Miete August;Wohnen;Miete
```

`api/tests/test_c24.py`:
```python
from datetime import date
from pathlib import Path

import pytest

from app.c24 import C24ParseError, parse_c24_csv

FIX = Path(__file__).parent / "fixtures" / "c24_sample.csv"


def test_parses_fixture() -> None:
    rows = parse_c24_csv(FIX.read_bytes())
    assert len(rows) == 5
    r = rows[0]
    assert r.booked == date(2026, 7, 29)
    assert r.amount_minor == -3490
    assert r.merchant == "REWE Markt GmbH"
    assert r.c24_category == "Lebensmittel"
    assert r.raw["IBAN"] == "DE89370400440532013000"
    assert rows[2].amount_minor == 320000


def test_latin1_fallback() -> None:
    data = FIX.read_bytes().decode().replace("Überweisung", "Überweisung").encode("latin-1")
    assert len(parse_c24_csv(data)) == 5


def test_unknown_headers_raise() -> None:
    with pytest.raises(C24ParseError) as e:
        parse_c24_csv(b"foo;bar\n1;2\n")
    assert "foo" in str(e.value)
```

- [ ] **Step 2: Реализация**

`api/app/c24.py`:
```python
"""Парсер CSV-экспорта C24. Формат чужой — весь маппинг в ALIASES."""
import csv
import io
from dataclasses import dataclass
from datetime import date, datetime

from app.money import parse_amount_minor

ALIASES: dict[str, list[str]] = {
    "booked": ["Buchungstag", "Datum", "Buchungsdatum"],
    "amount": ["Betrag", "Betrag (EUR)", "Umsatz"],
    "merchant": ["Empfänger", "Empfänger/Auftraggeber", "Name"],
    "purpose": ["Verwendungszweck", "Beschreibung"],
    "category": ["Kategorie"],
}


class C24ParseError(ValueError):
    pass


@dataclass
class C24Row:
    booked: date
    amount_minor: int
    merchant: str
    purpose: str
    c24_category: str | None
    raw: dict[str, str]


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _resolve(headers: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for field, names in ALIASES.items():
        for n in names:
            if n in headers:
                out[field] = n
                break
        else:
            if field != "category":  # категория опциональна
                raise C24ParseError(
                    f"колонка «{field}» не найдена; заголовки файла: {headers}"
                )
    return out


def parse_c24_csv(data: bytes) -> list[C24Row]:
    reader = csv.DictReader(io.StringIO(_decode(data)), delimiter=";")
    if not reader.fieldnames:
        raise C24ParseError("пустой файл")
    col = _resolve(list(reader.fieldnames))
    rows: list[C24Row] = []
    for line in reader:
        if not (line.get(col["booked"]) or "").strip():
            continue  # пустые/итоговые строки
        rows.append(
            C24Row(
                booked=datetime.strptime(line[col["booked"]].strip(), "%d.%m.%Y").date(),
                amount_minor=parse_amount_minor(line[col["amount"]]),
                merchant=(line.get(col["merchant"]) or "").strip(),
                purpose=(line.get(col["purpose"]) or "").strip(),
                c24_category=(line.get(col.get("category", "")) or "").strip() or None,
                raw={k: (v or "") for k, v in line.items()},
            )
        )
    return rows
```

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_c24.py -q`; `git commit -am "feat: парсер CSV C24 (алиасы колонок, latin-1 fallback)"`

---

### Task 7: Роутеры accounts + categories

**Files:**
- Create: `api/app/schemas.py`, `api/app/routers/{__init__,accounts,categories}.py`
- Modify: `api/app/main.py` (подключить роутеры)
- Test: `api/tests/test_refs_api.py`

**Interfaces:**
- Produces: `GET /accounts → [AccountOut]`, `GET /categories → [CategoryOut]`; `schemas.AccountOut(id,name,currency,kind,is_active)`, `schemas.CategoryOut(id,name,icon,parent_id)`. Роутеры включаются `app.include_router(...)` в `main.py`.

🎓 **Зачем:** первые «настоящие» эндпоинты с БД. Pydantic-схемы отделяют модель БД от контракта API — фронт видит только то, что мы решили показать; менять таблицы можно, не ломая клиентов.

- [ ] **Step 1: Падающий тест**

`api/tests/test_refs_api.py`:
```python
from app.models import Account, Category


async def test_accounts_and_categories(client, session) -> None:
    session.add(Account(name="C24", currency="EUR"))
    session.add(Category(name="Продукты", icon="🛒"))
    await session.commit()

    accs = (await client.get("/accounts")).json()
    cats = (await client.get("/categories")).json()
    assert accs[0]["name"] == "C24" and accs[0]["currency"] == "EUR"
    assert cats[0]["name"] == "Продукты"
    assert "c24_names" not in cats[0]      # внутренности не светим
```

- [ ] **Step 2: Схемы и роутеры**

`api/app/schemas.py` (начало файла, дополняется задачами 8–10):
```python
import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    currency: str
    kind: str
    is_active: bool


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    icon: str
    parent_id: uuid.UUID | None
```

`api/app/routers/accounts.py`:
```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Account
from app.schemas import AccountOut

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
async def list_accounts(s: AsyncSession = Depends(get_session)) -> list[Account]:
    return list(await s.scalars(select(Account).where(Account.is_active).order_by(Account.name)))
```

`api/app/routers/categories.py` — аналогично: `select(Category).order_by(Category.name)`, `response_model=list[CategoryOut]`.

В `api/app/main.py` добавь:
```python
from app.routers import accounts, categories
app.include_router(accounts.router)
app.include_router(categories.router)
```

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_refs_api.py -q`; `git commit -am "feat: справочные эндпоинты accounts/categories"`

---

### Task 8: transactions API

**Files:**
- Create: `api/app/routers/transactions.py`; Modify: `api/app/schemas.py`, `api/app/main.py`
- Test: `api/tests/test_transactions_api.py`

**Interfaces:**
- Produces:
  - `GET /transactions?from=ISO&to=ISO&account_id=` → `[TxOut]` (сорт. occurred_at desc)
  - `POST /transactions` body `TxIn(account_id, amount_minor, occurred_at, merchant="", note="", category_id=None)` → 201 `TxOut`; валюта берётся у счёта; fx считается через `fx.to_eur_minor`; `source="manual"`.
  - `PATCH /transactions/{id}` body `TxPatch(amount_minor?, occurred_at?, merchant?, note?, category_id?)` → `TxOut`; при смене суммы база пересчитывается по сохранённому `fx_rate`.
  - `DELETE /transactions/{id}` → 204.
  - `schemas.TxOut(id, account_id, amount_minor, currency, amount_base_minor, occurred_at, merchant, note, category_id, source, status)`.

🎓 **Зачем:** правка суммы пересчитывает базу по **сохранённому** курсу, не по сегодняшнему — иначе редактирование меняло бы историю задним числом (принцип неизменности курса из спеки). FX-недоступность отдаём как 503 с человеческим текстом: честная деградация вместо тихой записи без базовой суммы.

- [ ] **Step 1: Падающие тесты**

`api/tests/test_transactions_api.py`:
```python
from datetime import date
from decimal import Decimal

from app import fx
from app.models import Account


async def _acc(session, currency="EUR") -> str:
    a = Account(name=f"t-{currency}", currency=currency)
    session.add(a)
    await session.commit()
    return str(a.id)


async def test_manual_eur_crud(client, session) -> None:
    acc = await _acc(session)
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -3490,
        "occurred_at": "2026-07-29T12:00:00Z", "merchant": "REWE",
    })
    assert r.status_code == 201
    tx = r.json()
    assert tx["amount_base_minor"] == -3490 and tx["currency"] == "EUR"

    r = await client.patch(f"/transactions/{tx['id']}", json={"amount_minor": -4000})
    assert r.json()["amount_base_minor"] == -4000

    assert (await client.delete(f"/transactions/{tx['id']}")).status_code == 204
    assert (await client.get("/transactions")).json() == []


async def test_manual_uah_uses_fx(client, session, monkeypatch) -> None:
    async def fake(d: date) -> Decimal:
        return Decimal("45.00")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()
    acc = await _acc(session, "UAH")
    r = await client.post("/transactions", json={
        "account_id": acc, "amount_minor": -45000,
        "occurred_at": "2026-07-29T12:00:00Z", "merchant": "Uklon",
    })
    body = r.json()
    assert body["amount_base_minor"] == -1000 and body["currency"] == "UAH"


async def test_filter_period(client, session) -> None:
    acc = await _acc(session)
    for day, amt in [("2026-07-01", -100), ("2026-07-15", -200), ("2026-08-01", -300)]:
        await client.post("/transactions", json={
            "account_id": acc, "amount_minor": amt, "occurred_at": f"{day}T10:00:00Z",
        })
    r = await client.get("/transactions", params={"from": "2026-07-01", "to": "2026-07-31"})
    assert [t["amount_minor"] for t in r.json()] == [-200, -100]
```

- [ ] **Step 2: Реализация**

Дополни `api/app/schemas.py`:
```python
class TxIn(BaseModel):
    account_id: uuid.UUID
    amount_minor: int
    occurred_at: datetime
    merchant: str = ""
    note: str = ""
    category_id: uuid.UUID | None = None


class TxPatch(BaseModel):
    amount_minor: int | None = None
    occurred_at: datetime | None = None
    merchant: str | None = None
    note: str | None = None
    category_id: uuid.UUID | None = None


class TxOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    amount_minor: int
    currency: str
    amount_base_minor: int
    occurred_at: datetime
    merchant: str
    note: str
    category_id: uuid.UUID | None
    source: str
    status: str
```

`api/app/routers/transactions.py`:
```python
import uuid
from datetime import date, datetime, time, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import fx
from app.db import get_session
from app.models import Account, Transaction
from app.schemas import TxIn, TxOut, TxPatch

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=list[TxOut])
async def list_tx(
    s: AsyncSession = Depends(get_session),
    from_: date | None = None,
    to: date | None = None,
    account_id: uuid.UUID | None = None,
):
    q = select(Transaction).order_by(Transaction.occurred_at.desc())
    if from_:
        q = q.where(Transaction.occurred_at >= datetime.combine(from_, time.min, timezone.utc))
    if to:
        q = q.where(Transaction.occurred_at <= datetime.combine(to, time.max, timezone.utc))
    if account_id:
        q = q.where(Transaction.account_id == account_id)
    return list(await s.scalars(q))


# FastAPI: параметр `from` — зарезервированное слово, поэтому альяс
list_tx.__signature__ = None  # noqa: E305 — см. Query(alias="from") ниже в реальном коде
```

**Важно:** `from` — ключевое слово Python. Используй `from_: date | None = Query(None, alias="from")` (импорт `Query` из fastapi) — строка с `__signature__` выше не нужна, это напоминание; в реальном коде просто alias.

```python
@router.post("", response_model=TxOut, status_code=201)
async def create_tx(body: TxIn, s: AsyncSession = Depends(get_session)):
    acc = await s.get(Account, body.account_id)
    if not acc:
        raise HTTPException(404, "счёт не найден")
    try:
        base, rate = await fx.to_eur_minor(body.amount_minor, acc.currency, body.occurred_at.date())
    except fx.FxUnavailable as e:
        raise HTTPException(503, f"курс недоступен: {e}") from e
    tx = Transaction(
        account_id=acc.id, amount_minor=body.amount_minor, currency=acc.currency,
        amount_base_minor=base, fx_rate=rate, occurred_at=body.occurred_at,
        merchant=body.merchant, note=body.note, category_id=body.category_id,
        source="manual",
    )
    s.add(tx)
    await s.commit()
    await s.refresh(tx)
    return tx


@router.patch("/{tx_id}", response_model=TxOut)
async def patch_tx(tx_id: uuid.UUID, body: TxPatch, s: AsyncSession = Depends(get_session)):
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(tx, k, v)
    if "amount_minor" in data:  # база — по сохранённому курсу, история неизменна
        tx.amount_base_minor = int(
            (Decimal(tx.amount_minor) / tx.fx_rate).quantize(Decimal(1), ROUND_HALF_UP)
        )
    await s.commit()
    await s.refresh(tx)
    return tx


@router.delete("/{tx_id}", status_code=204)
async def delete_tx(tx_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    await s.delete(tx)
    await s.commit()
```

Подключи в `main.py`: `app.include_router(transactions.router)`.

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_transactions_api.py -q`; `git commit -am "feat: CRUD операций с фиксацией курса"`

---

### Task 9: imports API — preview и commit

**Files:**
- Create: `api/app/routers/imports.py`; Modify: `api/app/main.py`
- Test: `api/tests/test_import_api.py`

**Interfaces:**
- Produces:
  - `POST /imports/c24/preview` (multipart `file`, query `account_id`) → `{"rows":[{booked, amount_minor, merchant, purpose, c24_category, category_id, category_name, duplicate}], "total": N, "duplicates": M, "unmapped": ["...категории C24 без маппинга"]}`
  - `POST /imports/c24/commit` (тот же вход) → `{"inserted": N, "skipped": M}`. Вставка `INSERT … ON CONFLICT DO NOTHING`; category по `c24_names` (case-insensitive), иначе «Прочее»; `occurred_at = booked 12:00 UTC`; `raw_payload = row.raw`; `source="csv_c24"`.

🎓 **Зачем:** commit принимает файл повторно, а не «сессию предпросмотра» — сервер без состояния: нечему протухать, нечего чистить, файл маленький. Дедуп двухслойный: preview честно показывает, что будет пропущено (запрос по отпечаткам), а commit страхуется констрейнтом БД — даже если два запроса придут одновременно.

- [ ] **Step 1: Падающие тесты**

`api/tests/test_import_api.py`:
```python
from pathlib import Path

from app.models import Account, Category

FIX = (Path(__file__).parent / "fixtures" / "c24_sample.csv").read_bytes()


async def _setup(session) -> str:
    a = Account(name="C24", currency="EUR")
    session.add_all([
        a,
        Category(name="Продукты", icon="🛒", c24_names=["Lebensmittel"]),
        Category(name="Прочее", icon="▫️", c24_names=[]),
    ])
    await session.commit()
    return str(a.id)


def _file():
    return {"file": ("tx.csv", FIX, "text/csv")}


async def test_preview(client, session) -> None:
    acc = await _setup(session)
    r = await client.post(f"/imports/c24/preview?account_id={acc}", files=_file())
    body = r.json()
    assert body["total"] == 5 and body["duplicates"] == 0
    first = body["rows"][0]
    assert first["category_name"] == "Продукты" and first["duplicate"] is False
    assert "Wohnen" in body["unmapped"]          # маппинга нет → в Прочее


async def test_commit_idempotent(client, session) -> None:
    acc = await _setup(session)
    r1 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=_file())).json()
    assert r1 == {"inserted": 5, "skipped": 0}
    r2 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=_file())).json()
    assert r2 == {"inserted": 0, "skipped": 5}   # повторная загрузка ничего не дублирует
    pr = (await client.post(f"/imports/c24/preview?account_id={acc}", files=_file())).json()
    assert pr["duplicates"] == 5
```

- [ ] **Step 2: Реализация**

`api/app/routers/imports.py`:
```python
import uuid
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.c24 import C24ParseError, C24Row, parse_c24_csv
from app.db import get_session
from app.dedupe import fingerprint
from app.models import Account, Category, Transaction

router = APIRouter(prefix="/imports/c24", tags=["imports"])


async def _prepare(account_id: uuid.UUID, file: UploadFile, s: AsyncSession):
    acc = await s.get(Account, account_id)
    if not acc:
        raise HTTPException(404, "счёт не найден")
    try:
        rows = parse_c24_csv(await file.read())
    except C24ParseError as e:
        raise HTTPException(422, str(e)) from e
    cats = list(await s.scalars(select(Category)))
    cat_by_c24 = {n.lower(): c for c in cats for n in c.c24_names}
    other = next((c for c in cats if c.name == "Прочее"), None)
    fps = [fingerprint(str(acc.id), r.booked.isoformat(), r.amount_minor, r.merchant, r.purpose) for r in rows]
    existing = set(
        await s.scalars(select(Transaction.external_id).where(
            Transaction.account_id == acc.id, Transaction.external_id.in_(fps)))
    )
    return acc, rows, fps, cat_by_c24, other, existing


def _category(row: C24Row, cat_by_c24, other):
    if row.c24_category and row.c24_category.lower() in cat_by_c24:
        return cat_by_c24[row.c24_category.lower()]
    return other


@router.post("/preview")
async def preview(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, fps, cat_by_c24, other, existing = await _prepare(account_id, file, s)
    out, unmapped = [], set()
    for row, fp in zip(rows, fps):
        cat = _category(row, cat_by_c24, other)
        if row.c24_category and (not cat or cat is other):
            unmapped.add(row.c24_category)
        out.append({
            "booked": row.booked.isoformat(), "amount_minor": row.amount_minor,
            "merchant": row.merchant, "purpose": row.purpose,
            "c24_category": row.c24_category,
            "category_id": str(cat.id) if cat else None,
            "category_name": cat.name if cat else None,
            "duplicate": fp in existing,
        })
    return {"rows": out, "total": len(out),
            "duplicates": sum(r["duplicate"] for r in out), "unmapped": sorted(unmapped)}


@router.post("/commit")
async def commit(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, fps, cat_by_c24, other, _ = await _prepare(account_id, file, s)
    values = [{
        "account_id": acc.id, "amount_minor": r.amount_minor, "currency": acc.currency,
        "amount_base_minor": r.amount_minor,  # C24 = EUR = база; иные валюты CSV — не в срезе 1
        "occurred_at": datetime.combine(r.booked, time(12, 0), timezone.utc),
        "booked_at": datetime.combine(r.booked, time(12, 0), timezone.utc),
        "merchant": r.merchant, "note": r.purpose,
        "category_id": (c := _category(r, cat_by_c24, other)) and c.id,
        "source": "csv_c24", "external_id": fp, "raw_payload": r.raw,
        "status": "confirmed",
    } for r, fp in zip(rows, fps)]
    stmt = pg_insert(Transaction).values(values).on_conflict_do_nothing(
        constraint="uq_tx_account_external").returning(Transaction.id)
    inserted = len((await s.execute(stmt)).all())
    await s.commit()
    return {"inserted": inserted, "skipped": len(values) - inserted}
```

Подключи в `main.py`: `app.include_router(imports.router)`.

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_import_api.py -q`; `git commit -am "feat: импорт CSV C24 — preview и идемпотентный commit"`

---

### Task 10: summary API

**Files:**
- Create: `api/app/routers/summary.py`; Modify: `api/app/main.py`
- Test: `api/tests/test_summary_api.py`

**Interfaces:**
- Produces: `GET /summary?display=UAH(optional)` →
```json
{
  "balance_base_minor": 421840,
  "accounts": [{"id","name","currency","balance_minor","balance_base_minor"}],
  "month": {"spent_base_minor": -134020, "prev_spent_base_minor": -119600},
  "display": {"currency": "UAH", "rate": "45.00", "balance_minor": 18982800}  // только при ?display=
}
```
- «Потрачено» = сумма отрицательных `amount_base_minor` за календарный месяц по `occurred_at`; сравнение — прошлый календарный месяц.

🎓 **Зачем:** это данные живой шторки — эндпоинт обязан быть одним быстрым запросом агрегации, без N+1. Балансы — производные от транзакций (суммы), никакого отдельного «поля баланс», которое может разъехаться. Смена отображаемой валюты — по сегодняшнему курсу поверх EUR-агрегатов, транзакции не трогаются (решение спеки §4).

- [ ] **Step 1: Падающий тест**

`api/tests/test_summary_api.py`:
```python
from datetime import datetime, timezone

from app.models import Account, Transaction


async def test_summary(client, session, monkeypatch) -> None:
    import app.routers.summary as sm
    monkeypatch.setattr(sm, "_now", lambda: datetime(2026, 7, 29, tzinfo=timezone.utc))

    a = Account(name="C24", currency="EUR")
    session.add(a)
    await session.flush()

    def tx(minor, day, month=7):
        return Transaction(
            account_id=a.id, amount_minor=minor, currency="EUR", amount_base_minor=minor,
            occurred_at=datetime(2026, month, day, 12, tzinfo=timezone.utc), source="manual",
        )
    session.add_all([tx(-3490, 29), tx(320000, 28), tx(-1000, 15, month=6)])
    await session.commit()

    body = (await client.get("/summary")).json()
    assert body["balance_base_minor"] == 320000 - 3490
    assert body["month"]["spent_base_minor"] == -3490
    assert body["month"]["prev_spent_base_minor"] == -1000
    assert body["accounts"][0]["balance_minor"] == 316510
```

- [ ] **Step 2: Реализация**

`api/app/routers/summary.py`:
```python
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import fx
from app.db import get_session
from app.models import Account, Transaction

router = APIRouter(tags=["summary"])


def _now() -> datetime:  # вынесено для подмены в тестах
    return datetime.now(timezone.utc)


def _month_bounds(d: date) -> tuple[date, date]:
    start = d.replace(day=1)
    prev_end = start
    prev_start = (start.replace(day=1) - __import__("datetime").timedelta(days=1)).replace(day=1)
    return start, prev_start


@router.get("/summary")
async def summary(display: str | None = None, s: AsyncSession = Depends(get_session)):
    today = _now().date()
    m_start, prev_start = _month_bounds(today)

    acc_rows = (await s.execute(
        select(Account, func.coalesce(func.sum(Transaction.amount_minor), 0),
               func.coalesce(func.sum(Transaction.amount_base_minor), 0))
        .outerjoin(Transaction, Transaction.account_id == Account.id)
        .where(Account.is_active).group_by(Account.id).order_by(Account.name)
    )).all()

    neg = case((Transaction.amount_base_minor < 0, Transaction.amount_base_minor), else_=0)
    spent, prev_spent = (await s.execute(select(
        func.coalesce(func.sum(neg).filter(Transaction.occurred_at >= m_start), 0),
        func.coalesce(func.sum(neg).filter(
            Transaction.occurred_at >= prev_start, Transaction.occurred_at < m_start), 0),
    ))).one()

    total = sum(base for _, _, base in acc_rows)
    out = {
        "balance_base_minor": int(total),
        "accounts": [{
            "id": str(a.id), "name": a.name, "currency": a.currency,
            "balance_minor": int(bal), "balance_base_minor": int(base),
        } for a, bal, base in acc_rows],
        "month": {"spent_base_minor": int(spent), "prev_spent_base_minor": int(prev_spent)},
    }
    if display and display != "EUR":
        try:
            _, rate = await fx.to_eur_minor(100, display, today)
        except fx.FxUnavailable as e:
            raise HTTPException(503, f"курс недоступен: {e}") from e
        out["display"] = {
            "currency": display, "rate": str(rate),
            "balance_minor": int((Decimal(total) * rate).quantize(Decimal(1), ROUND_HALF_UP)),
        }
    return out
```

Подключи в `main.py`. **Замечание к `_month_bounds`:** `__import__` внутри — уродство; вынеси `from datetime import timedelta` в импорты и перепиши аккуратно (это намеренная проверка внимательности исполнителя).

- [ ] **Step 3: Зелёные + Commit** — `uv run pytest tests/test_summary_api.py -q`; `git commit -am "feat: /summary — данные живой шторки"`

---

### Task 11: web-скелет + чистые библиотеки

**Files:**
- Create: `web/` (Vite scaffold), `web/Dockerfile`, `web/src/theme.css`, `web/src/lib/money.ts`, `web/src/lib/money.test.ts`, `web/src/lib/dates.ts`, `web/src/lib/dates.test.ts`, `web/src/api/client.ts`
- Modify: `docker-compose.yml` (сервис web)

**Interfaces:**
- Produces:
  - `lib/money.ts`: `formatMinor(minor: number, currency: string): string` (`-134020,"EUR" → "−1 340,20 €"`; UAH → `"₴"`), `parseAmountInput(text: string): number` (`"34,90" → 3490`, бросает на мусор).
  - `lib/dates.ts`: `groupByDay<T extends {occurred_at: string}>(items: T[]): {day: string; label: string; items: T[]}[]` — label «Сегодня»/«Вчера»/«29 июля».
  - `api/client.ts`: `api.get<T>(path)`, `api.post<T>(path, body|FormData)`, `api.patch`, `api.del`; базовый URL `/api`; типы `Summary`, `Tx`, `AccountT`, `CategoryT`, `ImportPreview` — зеркала схем задач 7–10.
  - Vite dev-proxy: `/api/*` → `http://api:8000/*` (в докере) / `localhost:8000` локально.

🎓 **Зачем:** прокси `/api` делает фронт и бэк одним origin — CORS-боль исчезает, и с телефона по Tailscale работает тот же адрес. Деньги форматируются из минорных прямо на фронте — единственное место деления на 100. Чистые функции с тестами — там, где реальная логика; JSX-обвязку тестами не покрываем (решение спеки §8).

- [ ] **Step 1: Scaffold**

```bash
cd /Users/ruslan/Projects/finance
npm create vite@latest web -- --template react-ts
cd web && npm i && npm i @tanstack/react-query react-router-dom
npm i -D vitest tailwindcss @tailwindcss/vite
```

`web/vite.config.ts`:
```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    proxy: { "/api": { target: process.env.API_URL ?? "http://localhost:8000", rewrite: p => p.replace(/^\/api/, "") } },
  },
  test: { environment: "node" },
});
```

`web/src/theme.css`:
```css
@import "tailwindcss";

@theme {
  --color-bg: #0e1013;
  --color-srf: #14171b;
  --color-srf2: #1a1e23;
  --color-line: #232930;
  --color-ink: #dde2e7;
  --color-dim: #848c95;
  --color-accent: #8fc5a8;
  --color-accent-dim: #22322b;
  --color-neg: #e09088;
}

body { @apply bg-bg text-ink; font-variant-numeric: tabular-nums; }
```

- [ ] **Step 2: Падающие тесты чистых функций**

`web/src/lib/money.test.ts`:
```ts
import { describe, expect, it } from "vitest";
import { formatMinor, parseAmountInput } from "./money";

describe("formatMinor", () => {
  it("EUR с узким пробелом тысяч и запятой", () => {
    expect(formatMinor(-134020, "EUR")).toBe("−1 340,20 €");
    expect(formatMinor(320000, "EUR")).toBe("+3 200,00 €");
    expect(formatMinor(-45000, "UAH")).toBe("−450,00 ₴");
  });
});

describe("parseAmountInput", () => {
  it("запятая и точка равнозначны", () => {
    expect(parseAmountInput("34,90")).toBe(3490);
    expect(parseAmountInput("34.9")).toBe(3490);
    expect(parseAmountInput("1200")).toBe(120000);
  });
  it("мусор бросает", () => {
    expect(() => parseAmountInput("abc")).toThrow();
    expect(() => parseAmountInput("")).toThrow();
  });
});
```

`web/src/lib/dates.test.ts`:
```ts
import { describe, expect, it, vi } from "vitest";
import { groupByDay } from "./dates";

describe("groupByDay", () => {
  it("группирует и подписывает Сегодня/Вчера", () => {
    vi.setSystemTime(new Date("2026-07-29T15:00:00Z"));
    const g = groupByDay([
      { occurred_at: "2026-07-29T10:00:00Z" },
      { occurred_at: "2026-07-29T08:00:00Z" },
      { occurred_at: "2026-07-28T10:00:00Z" },
      { occurred_at: "2026-07-20T10:00:00Z" },
    ]);
    expect(g.map(x => x.label)).toEqual(["Сегодня", "Вчера", "20 июля"]);
    expect(g[0].items).toHaveLength(2);
  });
});
```

Run: `npx vitest run` → FAIL.

- [ ] **Step 3: Реализация**

`web/src/lib/money.ts`:
```ts
const SYMBOL: Record<string, string> = { EUR: "€", UAH: "₴" };

export function formatMinor(minor: number, currency: string): string {
  const sign = minor < 0 ? "−" : "+";
  const abs = Math.abs(minor);
  const whole = Math.trunc(abs / 100).toLocaleString("ru-RU").replace(/ /g, " ");
  const frac = String(abs % 100).padStart(2, "0");
  return `${sign}${whole},${frac} ${SYMBOL[currency] ?? currency}`;
}

export function parseAmountInput(text: string): number {
  const s = text.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(s)) throw new Error(`не сумма: ${text}`);
  const [w, f = ""] = s.split(".");
  return Number(w) * 100 + Number((f + "00").slice(0, 2));
}
```

`web/src/lib/dates.ts`:
```ts
const MONTHS = ["января","февраля","марта","апреля","мая","июня","июля","августа","сентября","октября","ноября","декабря"];

export function groupByDay<T extends { occurred_at: string }>(items: T[]) {
  const byDay = new Map<string, T[]>();
  for (const it of items) {
    const day = it.occurred_at.slice(0, 10);
    (byDay.get(day) ?? byDay.set(day, []).get(day)!).push(it);
  }
  const today = new Date().toISOString().slice(0, 10);
  const yest = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
  return [...byDay.entries()]
    .sort((a, b) => b[0].localeCompare(a[0]))
    .map(([day, list]) => ({
      day,
      label: day === today ? "Сегодня" : day === yest ? "Вчера"
        : `${Number(day.slice(8))} ${MONTHS[Number(day.slice(5, 7)) - 1]}`,
      items: list,
    }));
}
```

`web/src/api/client.ts`:
```ts
export type AccountT = { id: string; name: string; currency: string; kind: string; is_active: boolean };
export type CategoryT = { id: string; name: string; icon: string; parent_id: string | null };
export type Tx = {
  id: string; account_id: string; amount_minor: number; currency: string;
  amount_base_minor: number; occurred_at: string; merchant: string; note: string;
  category_id: string | null; source: string; status: string;
};
export type Summary = {
  balance_base_minor: number;
  accounts: { id: string; name: string; currency: string; balance_minor: number; balance_base_minor: number }[];
  month: { spent_base_minor: number; prev_spent_base_minor: number };
};
export type ImportPreview = {
  rows: { booked: string; amount_minor: number; merchant: string; purpose: string;
          c24_category: string | null; category_name: string | null; duplicate: boolean }[];
  total: number; duplicates: number; unmapped: string[];
};

const BASE = "/api";

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {} };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }
  const r = await fetch(BASE + path, init);
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  get: <T>(p: string) => req<T>("GET", p),
  post: <T>(p: string, b?: unknown) => req<T>("POST", p, b),
  patch: <T>(p: string, b?: unknown) => req<T>("PATCH", p, b),
  del: (p: string) => req<void>("DELETE", p),
};
```

Run: `npx vitest run` → все зелёные.

- [ ] **Step 4: Docker для web**

`web/Dockerfile`:
```dockerfile
FROM node:22-alpine
WORKDIR /srv/web
COPY package*.json ./
RUN npm ci
COPY . .
CMD ["npm", "run", "dev", "--", "--host"]
```
В `docker-compose.yml` добавь:
```yaml
  web:
    build: ./web
    environment: {API_URL: "http://api:8000"}
    ports: ["5173:5173"]
    volumes: ["./web:/srv/web", "/srv/web/node_modules"]
    depends_on: [api]
```
Run: `docker compose up -d --build web && curl -sI localhost:5173 | head -1` → `HTTP/1.1 200 OK`.

- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: web-скелет, токены темы, money/dates/api-клиент с тестами"`

---

### Task 12: Оболочка — живая шторка, нижняя навигация, Пульт

**Files:**
- Create: `web/src/components/{Layout,Sidebar,BottomNav}.tsx`, `web/src/pages/Pult.tsx`
- Modify: `web/src/App.tsx`, `web/src/main.tsx`

**Interfaces:**
- Consumes: `api.get<Summary>("/summary")`, `formatMinor`.
- Produces: `<Layout>` (роутер-обёртка: шторка ≥768px, нижняя панель <768px, `<Outlet/>`); маршруты `/` (Пульт), `/transactions`, `/accounts`, `/import`. Сводка — через `useQuery({queryKey:["summary"]})`; инвалидация ключа `["summary"]` обновляет шторку из любой страницы.

🎓 **Зачем:** живая шторка — витрина всего приложения, её данные (`/summary`) кешируются TanStack Query и инвалидируются после каждой мутации — так шторка «дышит» без ручной синхронизации. Один Layout на оба форм-фактора — не два приложения, а одна разметка с брейкпоинтом.

- [ ] **Step 1: main.tsx + App.tsx**

`web/src/main.tsx`:
```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./theme.css";

const qc = new QueryClient();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter><App /></BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
```

`web/src/App.tsx`:
```tsx
import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Pult from "./pages/Pult";
import Transactions from "./pages/Transactions";
import Accounts from "./pages/Accounts";
import ImportC24 from "./pages/ImportC24";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Pult />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/import" element={<ImportC24 />} />
      </Route>
    </Routes>
  );
}
```
(Страницы Transactions/Accounts/ImportC24 пока заглушки `export default () => <div className="p-6 text-dim">скоро</div>` — наполняются задачами 13–14; без них роутер не соберётся.)

- [ ] **Step 2: Sidebar (живая шторка)**

`web/src/components/Sidebar.tsx`:
```tsx
import { useQuery } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import { api, type Summary } from "../api/client";
import { formatMinor } from "../lib/money";

const nav = [
  { to: "/", label: "Пульт", icon: "▦" },
  { to: "/transactions", label: "Операции", icon: "⇄" },
  { to: "/accounts", label: "Счета", icon: "▤" },
  { to: "/import", label: "Импорт C24", icon: "⤓" },
];
const soon = [
  { label: "Обзор" }, { label: "Инвестиции" }, { label: "Задачи" }, { label: "Заметки" },
];

export default function Sidebar() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const spent = data?.month.spent_base_minor ?? 0;
  const prev = data?.month.prev_spent_base_minor ?? 0;
  const pct = prev ? Math.min(100, Math.round((spent / prev) * 100)) : 0;

  return (
    <aside className="hidden md:flex w-60 shrink-0 flex-col border-r border-line bg-srf px-3 pt-4 pb-3">
      <div className="flex items-center gap-2 px-1 pb-3">
        <span className="flex h-6 w-6 items-center justify-center rounded-md bg-accent-dim text-accent text-xs">◆</span>
        <b className="text-sm">Forge</b>
      </div>

      <div className="mb-3 rounded-xl border border-line bg-gradient-to-br from-[#1d2c25] to-[#151a1e] p-3">
        <div className="text-[10px] uppercase tracking-widest text-dim">Всего · {data?.accounts.length ?? 0} счёта</div>
        <div className="mt-1 text-xl font-semibold">{data ? formatMinor(data.balance_base_minor, "EUR").replace("+", "") : "…"}</div>
        <div className="mt-1 flex justify-between text-[11px] text-dim">
          <span>этот месяц</span>
          <span className="text-neg">{data ? formatMinor(spent, "EUR") : "…"}</span>
        </div>
        <div className="mt-2 h-1 overflow-hidden rounded bg-[#233029]">
          <div className="h-full bg-accent/70" style={{ width: `${pct}%` }} />
        </div>
        <div className="mt-1 text-[10px] text-dim">{pct}% от расходов прошлого месяца</div>
      </div>

      <nav className="flex flex-col gap-0.5">
        {nav.map(n => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"}
            className={({ isActive }) =>
              `flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm ${isActive ? "bg-srf2 text-ink" : "text-dim hover:text-ink"}`}>
            <span className="w-4 text-center text-accent/80">{n.icon}</span>{n.label}
          </NavLink>
        ))}
      </nav>

      <div className="mt-4 px-1 text-[10px] uppercase tracking-widest text-dim/60">Скоро</div>
      <div className="mt-1 flex flex-col gap-1.5">
        {soon.map(s => (
          <div key={s.label} className="rounded-lg border border-line bg-srf2/60 px-2.5 py-1.5 text-sm text-dim/50">{s.label}</div>
        ))}
      </div>

      <div className="mt-auto flex items-center gap-2 border-t border-line pt-3 px-1">
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent-dim text-xs text-accent">Р</span>
        <span className="text-sm">Руслан</span>
      </div>
    </aside>
  );
}
```

- [ ] **Step 3: BottomNav + Layout + Пульт**

`web/src/components/BottomNav.tsx`:
```tsx
import { NavLink } from "react-router-dom";

const items = [
  { to: "/", label: "Пульт" },
  { to: "/transactions", label: "Операции" },
  { to: "/import", label: "Импорт" },
  { to: "/accounts", label: "Счета" },
];

export default function BottomNav() {
  return (
    <nav className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-line bg-srf py-2 md:hidden">
      {items.map(i => (
        <NavLink key={i.to} to={i.to} end={i.to === "/"}
          className={({ isActive }) => `text-xs ${isActive ? "text-accent font-semibold" : "text-dim"}`}>
          {i.label}
        </NavLink>
      ))}
    </nav>
  );
}
```

`web/src/components/Layout.tsx`:
```tsx
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import BottomNav from "./BottomNav";

export default function Layout() {
  return (
    <div className="flex min-h-dvh">
      <Sidebar />
      <main className="min-w-0 flex-1 pb-16 md:pb-0"><Outlet /></main>
      <BottomNav />
    </div>
  );
}
```

`web/src/pages/Pult.tsx`:
```tsx
import { useQuery } from "@tanstack/react-query";
import { api, type Summary } from "../api/client";
import { formatMinor } from "../lib/money";

export default function Pult() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const spent = data?.month.spent_base_minor ?? 0;
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Пульт</h1>
      <div className="grid grid-cols-2 gap-3 md:max-w-2xl md:grid-cols-3">
        <div className="col-span-2 rounded-xl border border-line border-t-2 border-t-accent bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Финансы</div>
          <div className="mt-1 text-2xl font-semibold">{data ? formatMinor(data.balance_base_minor, "EUR").replace("+", "") : "…"}</div>
          <div className="mt-1 text-sm text-dim">за месяц: <span className="text-neg">{formatMinor(spent, "EUR")}</span></div>
        </div>
        {["Задачи", "Привычки", "Заметки"].map(t => (
          <div key={t} className="rounded-xl border border-line bg-srf p-4 text-dim/50">
            <div className="text-[10px] uppercase tracking-widest">{t}</div>
            <div className="mt-1 text-sm">скоро</div>
          </div>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Проверка глазами** — `docker compose up -d && open http://localhost:5173`: тёмная тема, шторка с балансом (из сида — 0,00 €), нижняя панель при узком окне (DevTools responsive).

- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: оболочка — живая шторка, нижняя навигация, Пульт"`

---

### Task 13: Страница «Операции» — список, период, ручной ввод, правка

**Files:**
- Create: `web/src/components/TxModal.tsx`, `web/src/components/TransactionRow.tsx`
- Modify: `web/src/pages/Transactions.tsx` (замена заглушки)

**Interfaces:**
- Consumes: `api` (все методы), `groupByDay`, `formatMinor`, `parseAmountInput`, типы `Tx/AccountT/CategoryT`.
- Produces: страница `/transactions`: переключатель месяцев (текущий / −1 / −2), список групп по дням с заголовком-датой и суммой дня, «+ Добавить» и клик по строке → `TxModal` (создание/правка/удаление). После мутаций — `invalidateQueries(["transactions"])` и `["summary"]`.

🎓 **Зачем:** инвалидация двух ключей — то самое «шторка дышит»: добавил трату — баланс слева изменился без ручного протаскивания состояния. Модалка одна на создание и правку — форма различается только начальными значениями и наличием «Удалить».

- [ ] **Step 1: TransactionRow**

`web/src/components/TransactionRow.tsx`:
```tsx
import type { CategoryT, Tx } from "../api/client";
import { formatMinor } from "../lib/money";

export default function TransactionRow({ tx, cats, onClick }: {
  tx: Tx; cats: Map<string, CategoryT>; onClick: () => void;
}) {
  const cat = tx.category_id ? cats.get(tx.category_id) : undefined;
  return (
    <button onClick={onClick}
      className="flex w-full items-center gap-3 border-t border-line/60 px-4 py-2.5 text-left hover:bg-srf2/60">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-srf2 text-sm">
        {cat?.icon ?? "▫️"}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{tx.merchant || cat?.name || "Без названия"}</span>
        <span className="block text-xs text-dim">{cat?.name ?? "Без категории"}</span>
      </span>
      <span className="text-right">
        <span className={`block text-sm font-semibold ${tx.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
          {formatMinor(tx.amount_minor, tx.currency)}
        </span>
        {tx.currency !== "EUR" && (
          <span className="block text-[11px] text-dim">≈ {formatMinor(tx.amount_base_minor, "EUR")}</span>
        )}
      </span>
    </button>
  );
}
```

- [ ] **Step 2: TxModal**

`web/src/components/TxModal.tsx`:
```tsx
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type Tx } from "../api/client";
import { parseAmountInput } from "../lib/money";

export default function TxModal({ tx, accounts, cats, onClose }: {
  tx: Tx | null; accounts: AccountT[]; cats: CategoryT[]; onClose: () => void;
}) {
  const qc = useQueryClient();
  const [accountId, setAccountId] = useState(tx?.account_id ?? accounts[0]?.id ?? "");
  const [amount, setAmount] = useState(tx ? String(Math.abs(tx.amount_minor) / 100).replace(".", ",") : "");
  const [isExpense, setExpense] = useState(tx ? tx.amount_minor < 0 : true);
  const [date, setDate] = useState((tx?.occurred_at ?? new Date().toISOString()).slice(0, 10));
  const [merchant, setMerchant] = useState(tx?.merchant ?? "");
  const [categoryId, setCategoryId] = useState(tx?.category_id ?? "");
  const [err, setErr] = useState("");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["transactions"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      const minor = parseAmountInput(amount) * (isExpense ? -1 : 1);
      const body = {
        account_id: accountId, amount_minor: minor,
        occurred_at: `${date}T12:00:00Z`, merchant, category_id: categoryId || null,
      };
      return tx ? api.patch(`/transactions/${tx.id}`, body) : api.post("/transactions", body);
    },
    onSuccess: done,
    onError: (e: Error) => setErr(e.message),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/transactions/${tx!.id}`),
    onSuccess: done,
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";
  return (
    <div className="fixed inset-0 z-20 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf p-4 md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{tx ? "Операция" : "Новая операция"}</h2>
        <div className="flex flex-col gap-2.5">
          <div className="flex gap-2">
            <button className={`flex-1 rounded-lg border px-3 py-1.5 text-sm ${isExpense ? "border-neg/50 text-neg" : "border-line text-dim"}`} onClick={() => setExpense(true)}>Расход</button>
            <button className={`flex-1 rounded-lg border px-3 py-1.5 text-sm ${!isExpense ? "border-accent/60 text-accent" : "border-line text-dim"}`} onClick={() => setExpense(false)}>Доход</button>
          </div>
          <input className={field} placeholder="Сумма, напр. 34,90" value={amount} onChange={e => setAmount(e.target.value)} inputMode="decimal" />
          <select className={field} value={accountId} onChange={e => setAccountId(e.target.value)}>
            {accounts.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
          </select>
          <input className={field} type="date" value={date} onChange={e => setDate(e.target.value)} />
          <input className={field} placeholder="Контрагент" value={merchant} onChange={e => setMerchant(e.target.value)} />
          <select className={field} value={categoryId} onChange={e => setCategoryId(e.target.value)}>
            <option value="">Без категории</option>
            {cats.map(c => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
          </select>
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            {tx && <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" onClick={() => del.mutate()}>Удалить</button>}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent" onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Страница**

`web/src/pages/Transactions.tsx`:
```tsx
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type Tx } from "../api/client";
import { groupByDay } from "../lib/dates";
import { formatMinor } from "../lib/money";
import TransactionRow from "../components/TransactionRow";
import TxModal from "../components/TxModal";

function monthRange(offset: number) {
  const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - offset);
  const from = d.toISOString().slice(0, 10);
  d.setMonth(d.getMonth() + 1); d.setDate(0);
  return { from, to: d.toISOString().slice(0, 10), label: d.toLocaleString("ru", { month: "long" }) };
}

export default function Transactions() {
  const [offset, setOffset] = useState(0);
  const [modal, setModal] = useState<Tx | null | "new">(null);
  const { from, to } = monthRange(offset);

  const txs = useQuery({
    queryKey: ["transactions", from, to],
    queryFn: () => api.get<Tx[]>(`/transactions?from=${from}&to=${to}`),
  });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories") });
  const catMap = useMemo(() => new Map((cats.data ?? []).map(c => [c.id, c])), [cats.data]);
  const groups = useMemo(() => groupByDay(txs.data ?? []), [txs.data]);

  return (
    <div>
      <header className="flex items-center gap-3 border-b border-line px-4 py-3 md:px-6">
        <h1 className="text-base font-semibold">Операции</h1>
        <div className="flex rounded-lg border border-line bg-srf2 p-0.5 text-xs">
          {[0, 1, 2].map(o => (
            <button key={o} onClick={() => setOffset(o)}
              className={`rounded-md px-2.5 py-1 capitalize ${o === offset ? "bg-srf text-ink" : "text-dim"}`}>
              {monthRange(o).label}
            </button>
          ))}
        </div>
        <button onClick={() => setModal("new")}
          className="ml-auto rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Добавить</button>
      </header>

      {groups.map(g => (
        <section key={g.day}>
          <div className="flex justify-between px-4 pt-3 pb-1 text-[11px] uppercase tracking-wider text-dim md:px-6">
            <span>{g.label}</span>
            <span>{formatMinor(g.items.reduce((s, t) => s + t.amount_base_minor, 0), "EUR")}</span>
          </div>
          {g.items.map(t => (
            <TransactionRow key={t.id} tx={t} cats={catMap} onClick={() => setModal(t)} />
          ))}
        </section>
      ))}
      {txs.data?.length === 0 && (
        <p className="p-6 text-sm text-dim">Пока пусто. Добавь операцию или импортируй выписку C24.</p>
      )}

      {modal && (
        <TxModal tx={modal === "new" ? null : modal} accounts={accounts.data ?? []}
          cats={cats.data ?? []} onClose={() => setModal(null)} />
      )}
    </div>
  );
}
```

`web/src/pages/Accounts.tsx` (замена заглушки — просто список из summary):
```tsx
import { useQuery } from "@tanstack/react-query";
import { api, type Summary } from "../api/client";
import { formatMinor } from "../lib/money";

export default function Accounts() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Счета</h1>
      <div className="flex max-w-md flex-col gap-2">
        {data?.accounts.map(a => (
          <div key={a.id} className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3">
            <span><span className="text-sm font-medium">{a.name}</span> <span className="text-xs text-dim">· {a.currency}</span></span>
            <span className="text-sm font-semibold">{formatMinor(a.balance_minor, a.currency).replace("+", "")}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Ручная проверка** — добавь пару операций через UI (EUR и UAH-счёт), проверь: группировка по дням, пересчёт ₴→€ в строке, баланс в шторке обновился, правка и удаление работают.

- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: операции — список по дням, ручной ввод, правка, удаление"`

---

### Task 14: Импорт-страница, PWA, README, приёмка

**Files:**
- Modify: `web/src/pages/ImportC24.tsx`, `web/index.html`
- Create: `web/public/manifest.webmanifest`, `web/public/icon.svg`, `README.md`

**Interfaces:**
- Consumes: `api.post<ImportPreview>` с FormData, инвалидация `["transactions"]`, `["summary"]`.

🎓 **Зачем:** предпросмотр перед записью — контракт доверия: система показывает, что сделает, до того как сделала. PWA-манифест — «Добавить на экран Домой» на iPhone превращает вкладку в приложение.

- [ ] **Step 1: Страница импорта**

`web/src/pages/ImportC24.tsx`:
```tsx
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type ImportPreview } from "../api/client";
import { formatMinor } from "../lib/money";

export default function ImportC24() {
  const qc = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const [accountId, setAccountId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState("");
  const accId = accountId || accounts.data?.find(a => a.name === "C24")?.id || "";

  const form = () => { const f = new FormData(); f.append("file", file!); return f; };
  const doPreview = useMutation({
    mutationFn: () => api.post<ImportPreview>(`/imports/c24/preview?account_id=${accId}`, form()),
    onSuccess: setPreview,
    onError: (e: Error) => setResult(e.message),
  });
  const doCommit = useMutation({
    mutationFn: () => api.post<{ inserted: number; skipped: number }>(`/imports/c24/commit?account_id=${accId}`, form()),
    onSuccess: r => {
      setResult(`Импортировано: ${r.inserted}, пропущено дублей: ${r.skipped}`);
      setPreview(null); setFile(null);
      qc.invalidateQueries({ queryKey: ["transactions"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
    },
  });

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-1 text-lg font-semibold">Импорт выписки C24</h1>
      <p className="mb-4 text-sm text-dim">C24 → Transaktionen → экспорт CSV. Повторная загрузка того же файла безопасна.</p>

      <div className="flex max-w-xl flex-col gap-3">
        <select className="rounded-lg border border-line bg-srf2 px-3 py-2 text-sm" value={accId} onChange={e => setAccountId(e.target.value)}>
          {accounts.data?.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
        </select>
        <label className="flex cursor-pointer items-center justify-center rounded-xl border border-dashed border-line bg-srf p-6 text-sm text-dim hover:border-accent/50">
          {file ? file.name : "Выбери или перетащи CSV-файл"}
          <input type="file" accept=".csv" className="hidden"
            onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null); setResult(""); }} />
        </label>
        {file && !preview && (
          <button className="self-start rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent"
            onClick={() => doPreview.mutate()}>Предпросмотр</button>
        )}
        {result && <div className="text-sm text-accent">{result}</div>}
      </div>

      {preview && (
        <div className="mt-5 max-w-3xl">
          <div className="mb-2 text-sm">
            Найдено <b>{preview.total}</b>, дублей <b>{preview.duplicates}</b>
            {preview.unmapped.length > 0 && (
              <span className="text-dim"> · без маппинга (→ Прочее): {preview.unmapped.join(", ")}</span>
            )}
          </div>
          <div className="overflow-hidden rounded-xl border border-line">
            {preview.rows.map((r, i) => (
              <div key={i} className={`flex items-center gap-3 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0 ${r.duplicate ? "opacity-40" : ""}`}>
                <span className="w-20 shrink-0 text-xs text-dim">{r.booked}</span>
                <span className="min-w-0 flex-1 truncate">{r.merchant}</span>
                <span className="hidden w-28 shrink-0 truncate text-xs text-dim md:block">{r.category_name}</span>
                <span className={`shrink-0 font-semibold ${r.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
                  {formatMinor(r.amount_minor, "EUR")}
                </span>
                {r.duplicate && <span className="shrink-0 text-[10px] uppercase text-dim">дубль</span>}
              </div>
            ))}
          </div>
          <button className="mt-3 rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent"
            onClick={() => doCommit.mutate()}>
            Импортировать {preview.total - preview.duplicates}
          </button>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: PWA**

`web/public/manifest.webmanifest`:
```json
{
  "name": "Forge", "short_name": "Forge",
  "start_url": "/", "display": "standalone",
  "background_color": "#0e1013", "theme_color": "#0e1013",
  "icons": [{ "src": "/icon.svg", "sizes": "any", "type": "image/svg+xml" }]
}
```
`web/public/icon.svg`:
```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <rect width="100" height="100" rx="22" fill="#0e1013"/>
  <path d="M30 62 50 30l20 32-20 10z" fill="#8fc5a8"/>
</svg>
```
В `web/index.html` в `<head>`:
```html
<link rel="manifest" href="/manifest.webmanifest" />
<meta name="theme-color" content="#0e1013" />
<meta name="apple-mobile-web-app-capable" content="yes" />
<link rel="apple-touch-icon" href="/icon.svg" />
<title>Forge</title>
```

- [ ] **Step 3: README**

`README.md` — разделы (написать полноценно, коротко):
```markdown
# Forge — личная платформа (срез 1: Финансы)
## Запуск
docker compose up -d          # db + api + web
cd api && uv run alembic upgrade head && uv run python -m app.seed   # первый раз
open http://localhost:5173
## Тесты
cd api && uv run pytest -q
cd web && npx vitest run
## iPhone (Tailscale)
1. Tailscale на Mac и iPhone, один аккаунт.
2. На iPhone: http://<mac-tailscale-name>:5173 → Поделиться → «На экран Домой».
3. Mac не должен спать: Настройки → Battery → Prevent sleeping on power.
## Импорт C24
C24 → Transaktionen → экспорт CSV → страница «Импорт C24».
Если упало «колонка не найдена» — поправь ALIASES в api/app/c24.py (формат банка изменился).
```

- [ ] **Step 4: ПРИЁМКА (внешний критерий из спеки §8).** Вместе с пользователем: он выгружает **реальную** выписку C24 → импорт → операции видны с категориями, баланс в шторке совпадает с ожиданием → повторная загрузка того же файла: «Импортировано: 0». Если реальный формат сломал парсер — правим `ALIASES` + фикстуру (это ожидаемый сценарий Step 0 задачи 6).

- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: импорт C24 UI, PWA-манифест, README"`

---

### Task 15: CI — GitHub Actions

**Files:**
- Create: `.github/workflows/ci.yml`

🎓 **Зачем:** «принудительные тесты» из вакансии — это когда красный тест физически блокирует мердж, а не когда ты обещаешь себе их запускать. CI на каждый push — минимальная форма этой дисциплины.

- [ ] **Step 1: Спросить пользователя** — имя репозитория на GitHub (предложить `forge`, private). Затем: `gh repo create <name> --private --source . --push`.

- [ ] **Step 2: Workflow**

`.github/workflows/ci.yml`:
```yaml
name: ci
on: [push, pull_request]
jobs:
  api:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16-alpine
        env: {POSTGRES_USER: finance, POSTGRES_PASSWORD: finance, POSTGRES_DB: finance}
        ports: ["5433:5432"]
        options: >-
          --health-cmd "pg_isready -U finance" --health-interval 3s --health-retries 10
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v4
      - run: cd api && uv sync && uv run pytest -q
  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: {node-version: 22}
      - run: cd web && npm ci && npx vitest run && npm run build
```

- [ ] **Step 3: Push и проверка** — `git push`, затем `gh run watch` до зелёного.

- [ ] **Step 4: Commit финальный** — `git add -A && git commit -m "chore: CI — pytest + vitest + build" && git push`

---

## Самопроверка плана (выполнена)

- **Покрытие спеки:** §2 архитектура → T1, T11; §3 дизайн/шторка/Пульт/нижняя панель → T12; §4 модель/деньги/fx/правки → T2, T3, T5, T8; §5 импорт/дедуп/маппинг → T4, T6, T9; §4 «смена отображаемой валюты» → T10 (`?display=`); §8 тесты/приёмка → в каждой задаче + T14 Step 4; §9 CI → T15. UI-переключатель отображаемой валюты в настройках — **сознательно не в срезе 1** (эндпоинт готов, UI-настройки появятся при первом реальном запросе пользователя; зафиксировано здесь).
- **Плейсхолдеры:** роутер categories в T7 описан ссылкой на accounts с точным содержимым отличий; страницы-заглушки T12 имеют полный код-однострочник. Иных «TBD» нет.
- **Типы сквозные:** `TxOut` (T8) = `Tx` (T11); `Summary` (T10) = `Summary` (T11); `ImportPreview` (T9) = (T11); `fx.to_eur_minor` (T5) используется в T8/T10 с той же сигнатурой; `fingerprint` (T4) — в T9; `parse_c24_csv`/`C24Row` (T6) — в T9.
