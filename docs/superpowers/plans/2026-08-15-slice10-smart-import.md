# Умный импорт C24 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ручной CSV-импорт C24 корректно учитывает внутренние перемещения (копилки/Sparen/снятие налички) и распознаёт категории гибридно с уточнением и обучением; страница удобна на телефоне.

**Architecture:** Чистая логика правил в новом `app/c24_rules.py` (классификация типа операции + разрешение категории), вызывается из `routers/imports.py`. Снятие налички синтезирует парную запись на счёте «Наличные». Обучение категорий — в `Category.c24_names` (есть) + новая таблица `merchant_rule`.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, Postgres, pytest (api); React 19 + Vite + TS + Tailwind, vitest (web).

**Spec:** `docs/superpowers/specs/2026-08-15-slice10-smart-import-design.md`. Branch: `slice10-smart-import` (от `main`, уже создана).

## Global Constraints

- **Деньги — минорные целые, base EUR.** C24 = EUR.
- **Идемпотентность импорта** через `transactions.external_id` + `UNIQUE(account_id, external_id)` — не менять; синтетические записи получают свой `external_id`.
- **Тесты — чистая логика** (`api/tests/test_*.py`, `web/src/lib/*.test.ts`); эндпоинты — с БД (dev Postgres на 5433; поднять `docker compose up -d db`).
- **Статистика уже исключает `kind="transfer"`** из «потрачено» (срез 2) — не трогать.
- Команды: `cd api && uv run pytest`; `cd web && npm test && npm run build`.
- Миграция этой ветки — `0007_merchant_rule` (дормантная ветка C24 тоже заняла 0007 — не пересекаются, пока обе не в main).

---

### Task 1: Чистые правила `c24_rules.py` (TDD)

**Files:**
- Create: `api/app/c24_rules.py`
- Test: `api/tests/test_c24_rules.py`

**Interfaces:**
- Produces:
  - `TRANSFER_TYPES: set[str]` = `{"Pocket-Umbuchung", "Sparen"}`
  - `ATM_TYPE = "Bargeldabhebung"`
  - `is_transfer(transaktionstyp: str) -> bool`
  - `is_atm(transaktionstyp: str) -> bool`
  - `norm_merchant(s: str) -> str`
  - `resolve_category(c24_category: str | None, merchant: str, cat_by_c24: dict[str, "Category"], merchant_rules: dict[str, "Category"]) -> tuple[object | None, bool]` → `(category, needs_category)`

- [ ] **Step 1: Написать падающий тест `api/tests/test_c24_rules.py`**

```python
from app.c24_rules import is_transfer, is_atm, norm_merchant, resolve_category


def test_transfer_types():
    assert is_transfer("Pocket-Umbuchung")
    assert is_transfer("Sparen")
    assert is_transfer("Bargeldabhebung")   # снятие тоже перемещение (C24-сторона)
    assert not is_transfer("Kartenzahlung")
    assert not is_transfer("Gutschrift")


def test_is_atm():
    assert is_atm("Bargeldabhebung")
    assert not is_atm("Pocket-Umbuchung")


def test_norm_merchant():
    assert norm_merchant("  Kiosk   Hugo ") == "kiosk hugo"
    assert norm_merchant("LIDL") == "lidl"


def test_resolve_category_order():
    food = object()
    fuel = object()
    cat_by_c24 = {"lebensmittel": food}
    merchant_rules = {"jet": fuel}
    # 1) по категории C24
    assert resolve_category("Lebensmittel", "Lidl", cat_by_c24, merchant_rules) == (food, False)
    # 2) по получателю
    assert resolve_category(None, "JET", cat_by_c24, merchant_rules) == (fuel, False)
    # 3) непонятно
    assert resolve_category("Unbekannt", "NoName", cat_by_c24, merchant_rules) == (None, True)
```

- [ ] **Step 2: Запустить — убедиться, что падает**

Run: `cd api && uv run pytest tests/test_c24_rules.py -q`
Expected: FAIL (модуль `app.c24_rules` не найден).

- [ ] **Step 3: Реализовать `api/app/c24_rules.py`**

```python
"""Чистые правила импорта C24: классификация типа операции и разрешение категории.
Без БД/сети — юнит-тесты. Используется routers/imports.py."""
from __future__ import annotations

import re

TRANSFER_TYPES: set[str] = {"Pocket-Umbuchung", "Sparen"}
ATM_TYPE = "Bargeldabhebung"

_WS = re.compile(r"\s+")


def is_transfer(transaktionstyp: str) -> bool:
    return transaktionstyp in TRANSFER_TYPES or transaktionstyp == ATM_TYPE


def is_atm(transaktionstyp: str) -> bool:
    return transaktionstyp == ATM_TYPE


def norm_merchant(s: str) -> str:
    return _WS.sub(" ", (s or "").strip().lower())


def resolve_category(c24_category, merchant, cat_by_c24, merchant_rules):
    """Гибрид: C24-категория → правило по получателю → «нужно уточнить».
    Возвращает (category | None, needs_category: bool)."""
    if c24_category and c24_category.lower() in cat_by_c24:
        return cat_by_c24[c24_category.lower()], False
    m = norm_merchant(merchant)
    if m and m in merchant_rules:
        return merchant_rules[m], False
    return None, True
```

- [ ] **Step 4: Запустить — зелёный**

Run: `cd api && uv run pytest tests/test_c24_rules.py -q`
Expected: PASS (4 теста).

- [ ] **Step 5: Commit**

```bash
git add api/app/c24_rules.py api/tests/test_c24_rules.py
git commit -m "feat(import): чистые правила c24_rules (типы-переводы + гибрид категорий)"
```

---

### Task 2: Модель `MerchantRule` + миграция 0007

**Files:**
- Modify: `api/app/models.py` (добавить класс в конец)
- Create: `api/alembic/versions/0007_merchant_rule.py`

**Interfaces:**
- Produces: таблица `merchant_rule(id, merchant_norm UNIQUE, category_id FK→categories, created_at)`; ORM-класс `MerchantRule`.

- [ ] **Step 1: Добавить модель в `api/app/models.py`** (после последнего класса)

```python
class MerchantRule(Base):
    """Обучаемое правило «получатель → категория» для импорта C24."""
    __tablename__ = "merchant_rule"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    merchant_norm: Mapped[str] = mapped_column(Text, unique=True)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

- [ ] **Step 2: Создать миграцию `api/alembic/versions/0007_merchant_rule.py`**

```python
"""merchant_rule (обучаемые правила категорий импорта)

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-15 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'merchant_rule',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('merchant_norm', sa.Text(), nullable=False, unique=True),
        sa.Column('category_id', UUID(as_uuid=True), sa.ForeignKey('categories.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('merchant_rule')
```

- [ ] **Step 3: Проверить, что модель импортируется и метаданные валидны**

Run: `cd api && uv run python -c "from app.models import MerchantRule; print(MerchantRule.__tablename__)"`
Expected: печатает `merchant_rule` без ошибок.

- [ ] **Step 4: Commit**

```bash
git add api/app/models.py api/alembic/versions/0007_merchant_rule.py
git commit -m "feat(import): таблица merchant_rule + миграция 0007"
```

---

### Task 3: Перемещения — Sparen как transfer + снятие налички → «Наличные»

**Files:**
- Modify: `api/app/routers/imports.py` (импорт `c24_rules`; `_kind`; `_get_or_create_cash`; синтез записи налички в `commit`)
- Test: `api/tests/test_import_smart.py`

**Interfaces:**
- Consumes: `c24_rules.is_transfer`, `c24_rules.is_atm` (Task 1).
- Produces: снятие в банкомате → на C24 `kind=transfer`, на «Наличные» синтетическая `+сумма` (`external_id = <fp>:cash`).

- [ ] **Step 1: Написать падающий тест `api/tests/test_import_smart.py`**

```python
import io
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from app.main import app
from app.db import get_session
from app.auth import require_user
from app.models import Account, Transaction

CSV = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
    'Bargeldabhebung,15.06.2026,,"-50,00 €",ING-DiBa,,,,,096,C24 Smartkonto,,,\n'
    'Sparen,13.07.2026,,"192,11 €",C24 Smartkonto,,,,Einkommensverteiler,096,Sparen,,,\n'
    'Sparen,13.07.2026,,"-192,11 €",Sparen,,,,Einkommensverteiler,096,C24 Smartkonto,,,\n'
)


async def _seed_c24(session) -> Account:
    acc = Account(name="C24", currency="EUR", kind="bank")
    session.add(acc)
    await session.commit()
    return acc


async def test_atm_becomes_cash_transfer(client, session):
    acc = await _seed_c24(session)
    files = {"file": ("t.csv", io.BytesIO(CSV.encode()), "text/csv")}
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=files)
    assert r.status_code == 200
    txs = list(await session.scalars(select(Transaction)))
    # C24-строка снятия — transfer (не в «потрачено»)
    atm = [t for t in txs if t.amount_minor == -5000 and t.account_id == acc.id]
    assert atm and atm[0].kind == "transfer"
    # синтетическая запись на «Наличные» +50
    cash_acc = (await session.scalars(select(Account).where(Account.name == "Наличные"))).first()
    assert cash_acc is not None
    cash_tx = list(await session.scalars(select(Transaction).where(Transaction.account_id == cash_acc.id)))
    assert cash_tx and cash_tx[0].amount_minor == 5000 and cash_tx[0].kind == "transfer"
    # Sparen — transfer
    assert all(t.kind == "transfer" for t in txs if abs(t.amount_minor) == 19211)


async def test_atm_idempotent(client, session):
    acc = await _seed_c24(session)
    files = lambda: {"file": ("t.csv", io.BytesIO(CSV.encode()), "text/csv")}
    await client.post(f"/imports/c24/commit?account_id={acc.id}", files=files())
    r2 = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=files())
    assert r2.json()["inserted"] == 0
```

(Использует фикстуры `client`/`session` из `api/tests/conftest.py`.)

- [ ] **Step 2: Запустить — убедиться, что падает**

Run: `cd api && (docker compose -f ../docker-compose.yml up -d db >/dev/null 2>&1; uv run pytest tests/test_import_smart.py -q)`
Expected: FAIL (Наличные не создаётся / снятие не transfer).

- [ ] **Step 3: Реализация в `api/app/routers/imports.py`**

Заменить `_kind` и добавить синтез налички:

```python
from app import c24_rules  # вверху, к остальным импортам

def _kind(row: C24Row) -> str:
    return "transfer" if c24_rules.is_transfer(row.raw.get("Transaktionstyp", "")) else "regular"

async def _get_or_create_cash(s: AsyncSession) -> Account:
    acc = (await s.scalars(select(Account).where(
        Account.name == "Наличные", Account.kind == "bank"))).first()
    if not acc:
        acc = Account(name="Наличные", currency="EUR", kind="bank")
        s.add(acc)
        await s.flush()
    return acc
```

В `commit`, после формирования `values` для основных/копилочных строк, добавить синтетические записи налички для строк ATM:

```python
    cash_values = []
    atm_rows = [r for r in rows if c24_rules.is_atm(r.raw.get("Transaktionstyp", ""))]
    if atm_rows:
        cash = await _get_or_create_cash(s)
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
    all_values = values + cash_values
    inserted = 0
    if all_values:
        stmt = pg_insert(Transaction).values(all_values).on_conflict_do_nothing(
            constraint="uq_tx_account_external").returning(Transaction.id)
        inserted = len((await s.execute(stmt)).all())
    await s.commit()
    return {"inserted": inserted, "skipped": len(all_values) - inserted}
```

(Убрать прежний блок вставки `values`, заменив на `all_values`.)

- [ ] **Step 4: Запустить — зелёный**

Run: `cd api && uv run pytest tests/test_import_smart.py -q`
Expected: PASS (2 теста).

- [ ] **Step 5: Commit**

```bash
git add api/app/routers/imports.py api/tests/test_import_smart.py
git commit -m "feat(import): Sparen как transfer + снятие налички -> счёт «Наличные»"
```

---

### Task 4: Категории — гибрид + уточнение (needs_category) + обучение (overrides)

**Files:**
- Modify: `api/app/routers/imports.py` (`preview` отдаёт `needs_category`+`merchant`; `commit` принимает `overrides`, учит `c24_names`+`merchant_rule`, резолвит гибридно)
- Test: `api/tests/test_import_smart.py` (добавить)

**Interfaces:**
- Consumes: `c24_rules.resolve_category`, `norm_merchant` (Task 1); `MerchantRule` (Task 2).
- Produces: preview row поле `needs_category: bool`; commit query/body `overrides: list[{c24_category?, merchant?, category_id}]`.

- [ ] **Step 1: Добавить падающий тест в `api/tests/test_import_smart.py`**

```python
import uuid as _uuid
from app.models import Category, MerchantRule

CSV2 = (
    "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,"
    "Verwendungszweck,Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung\n"
    'Kartenzahlung,31.07.2026,,"-9,00 €",Kiosk Hugo,,,,,096,C24 Smartkonto,,,\n'
)

async def test_uncertain_flag_and_learning(client, session):
    acc = await _seed_c24(session)
    cat = Category(name="Развлечения", c24_names=[])
    session.add(cat); await session.commit()
    files = lambda: {"file": ("t.csv", io.BytesIO(CSV2.encode()), "text/csv")}
    # превью: категории нет ни по C24, ни по merchant → needs_category
    pv = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=files())
    assert pv.json()["rows"][0]["needs_category"] is True
    # commit с override по merchant → учим правило
    body = {"overrides": [{"merchant": "Kiosk Hugo", "category_id": str(cat.id)}]}
    r = await client.post(f"/imports/c24/commit?account_id={acc.id}", files=files(), data={"overrides": __import__("json").dumps(body["overrides"])})
    assert r.status_code == 200
    rule = (await session.scalars(select(MerchantRule).where(MerchantRule.merchant_norm == "kiosk hugo"))).first()
    assert rule is not None and rule.category_id == cat.id
    # следующее превью — уже не uncertain
    pv2 = await client.post(f"/imports/c24/preview?account_id={acc.id}", files=files())
    assert pv2.json()["rows"][0]["needs_category"] is False
    assert pv2.json()["rows"][0]["category_name"] == "Развлечения"
```

- [ ] **Step 2: Запустить — падает**

Run: `cd api && uv run pytest tests/test_import_smart.py::test_uncertain_flag_and_learning -q`
Expected: FAIL (`needs_category` нет / обучение не пишется).

- [ ] **Step 3: Реализация в `api/app/routers/imports.py`**

В `_prepare` дополнительно загрузить merchant-правила:

```python
    rules = list(await s.scalars(select(MerchantRule)))
    cats_by_id = {c.id: c for c in cats}
    merchant_rules = {r.merchant_norm: cats_by_id[r.category_id] for r in rules if r.category_id in cats_by_id}
    return acc, rows, cat_by_c24, other, merchant_rules
```

(Обновить распаковку `_prepare` в `preview`/`commit`; импортировать `MerchantRule`, `c24_rules`.)

Заменить `_category` на гибрид и прокинуть `merchant_rules`:

```python
def _resolve(row: C24Row, cat_by_c24, merchant_rules, other):
    cat, needs = c24_rules.resolve_category(row.c24_category, row.merchant, cat_by_c24, merchant_rules)
    return (cat or other), needs
```

В `preview` для каждой строки добавить `needs_category` в выходной dict (`_resolve(...)[1]`).

В `commit` принять overrides и учить ДО резолва:

```python
from fastapi import Form
import json as _json

@router.post("/commit")
async def commit(account_id: uuid.UUID, file: UploadFile,
                 overrides: str = Form("[]"), s: AsyncSession = Depends(get_session)):
    acc, rows, cat_by_c24, other, merchant_rules = await _prepare(account_id, file, s)
    for ov in _json.loads(overrides or "[]"):
        cat_id = uuid.UUID(ov["category_id"])
        cat = await s.get(Category, cat_id)
        if not cat:
            continue
        if ov.get("c24_category"):
            key = ov["c24_category"]
            if key.lower() not in [n.lower() for n in cat.c24_names]:
                cat.c24_names = [*cat.c24_names, key]
            cat_by_c24[key.lower()] = cat
        if ov.get("merchant"):
            mn = c24_rules.norm_merchant(ov["merchant"])
            existing = (await s.scalars(select(MerchantRule).where(MerchantRule.merchant_norm == mn))).first()
            if existing:
                existing.category_id = cat_id
            else:
                s.add(MerchantRule(merchant_norm=mn, category_id=cat_id))
            merchant_rules[mn] = cat
    await s.flush()
    # ... дальше как раньше, но категорию берём через _resolve(row, cat_by_c24, merchant_rules, other)[0]
```

(В `_tx_values` заменить вычисление категории на `_resolve(...)[0]`.)

- [ ] **Step 4: Запустить — зелёный (и весь smart-набор)**

Run: `cd api && uv run pytest tests/test_import_smart.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add api/app/routers/imports.py api/tests/test_import_smart.py
git commit -m "feat(import): гибрид категорий + needs_category + обучение (c24_names/merchant_rule)"
```

---

### Task 5: Фронт — уточнение категорий в превью + мобильная загрузка

**Files:**
- Modify: `web/src/api/client.ts` (тип `ImportPreview.rows[].needs_category`)
- Modify: `web/src/pages/ImportC24.tsx` (выпадашка категории у `needs_category`-строк; отправка `overrides`; адаптив)

**Interfaces:**
- Consumes: `needs_category`, `merchant`, `c24_category` из превью; `/categories` для списка; commit с `FormData` (`file` + `overrides` JSON).

- [ ] **Step 1: Тип в `web/src/api/client.ts`**

Добавить в `ImportPreview.rows[]` поля `needs_category: boolean; merchant: string` (merchant уже есть в ответе).

- [ ] **Step 2: `ImportC24.tsx` — уточнение + overrides + адаптив**

- Загрузить категории: `useQuery(["categories"], () => api.get<CategoryT[]>("/categories"))`.
- Состояние `const [cat, setCat] = useState<Record<string,string>>({})` — ключ `merchant` (или `c24_category`), значение `category_id`.
- Для строк превью с `needs_category` — рядом `<select>` из категорий (по умолчанию «— выбрать —»); `onChange` пишет в `cat`.
- В `doCommit`: собрать `overrides` из `cat` (`[{merchant, c24_category, category_id}]`), отправить `FormData` c `file` и `overrides=JSON.stringify(...)`.
- Адаптив: контейнеры `max-w-xl`/`max-w-3xl` → на телефоне полная ширина; строки превью `flex-wrap` или компактная раскладка; `<input type="file" accept=".csv,text/csv">`; тап-зоны кнопок/селектов ≥ 40px.

Пример сбора overrides:

```tsx
const overrides = Object.entries(cat)
  .filter(([, id]) => id)
  .map(([merchant, category_id]) => ({ merchant, category_id }));
const fd = new FormData();
fd.append("file", file!);
fd.append("overrides", JSON.stringify(overrides));
// api.post(`/imports/c24/commit?account_id=${accId}`, fd)
```

- [ ] **Step 3: Собрать фронт**

Run: `cd web && npm run build`
Expected: без ошибок типов/сборки.

- [ ] **Step 4: Commit**

```bash
git add web/src/api/client.ts web/src/pages/ImportC24.tsx
git commit -m "feat(web): уточнение категорий в превью импорта + мобильная загрузка"
```

---

### Task 6: Гейты и приёмка

- [ ] **Step 1:** `cd api && uv run pytest` — всё зелёное (старые + новые).
- [ ] **Step 2:** `cd web && npm test && npm run build` — зелёное.
- [ ] **Step 3:** Приёмка на реальном файле пользователя (`~/Downloads/Transaktionen-forge.csv`): снятие налички не растит «потрачено» и создаёт «Наличные»+сумма; Sparen/Pocket не в объёме; непонятная категория спрашивается один раз → следующий импорт ставит сам; заливка/превью удобны на узком окне.
- [ ] **Step 4 (после мержа):** деплой `./scripts/deploy.sh` (миграция 0007 применится).

---

## Self-Review

**Spec coverage:** §2 перемещения → Task 3 (Sparen transfer + ATM→Наличные); §3 категории/уточнение/обучение → Task 1 (resolve) + Task 2 (merchant_rule) + Task 4 (needs_category+overrides+learning) + Task 5 (UI); §4 мобильная загрузка → Task 5; §6 тесты → Tasks 1–4,6. ✓

**Placeholder scan:** без TBD; код приведён. Один осознанный «…» в Task 4 Step 3 — это указание «остальная часть commit без изменений, категория через `_resolve`», код изменения дан.

**Type consistency:** `_prepare` теперь возвращает 5 значений (обновить обе распаковки — отмечено); `resolve_category`/`_resolve` возвращают `(category, needs)`; `merchant_rule.merchant_norm` нормализуется через `c24_rules.norm_merchant` и в записи, и в чтении; ATM external_id = `<fp>:cash` уникален на счёте «Наличные».
