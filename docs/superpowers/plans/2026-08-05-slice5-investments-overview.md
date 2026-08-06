# Срез 5: Инвестиции и Обзор — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Учёт инвестиций (акции авто-котировки + кейсы CS ручные/импорт) с живым P&L, вход в общий «Всего», и раздел «Обзор» с data-driven графиком капитала/инвестиций/копилок за выбираемый период.

**Architecture:** Бэкенд FastAPI+SQLAlchemy: две новые таблицы (`investments`, `investment_value_log`), провайдер котировок за интерфейсом, история капитала/копилок выводится из существующих транзакций (running-sum), история инвестиций накапливается в логе. Фронт React+Vite+TS: страницы «Инвестиции» и «Обзор», лёгкий SVG-график.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy async, Alembic, Postgres, httpx; React 19, Vite, TypeScript, Tailwind v4, TanStack Query, vitest.

## Global Constraints

- Деньги — минорные целые (BigInteger). База — EUR. Позиция хранит стоимость в своей валюте; EUR — вид на чтении через `fx`.
- `fx`: USD→EUR через кросс НБУ (`uah_per_eur / uah_per_usd`). Существующий UAH-путь и его тест не ломать.
- `investment_value_log.value_base_minor` фиксируется по курсу на момент записи (история не «дрожит»).
- Котировки персистятся в строке позиции; обычные чтения в внешний API не ходят. Провайдер за интерфейсом `QuoteProvider`; первая реализация Finnhub, `FINNHUB_API_KEY` из env (не в git). Нет ключа → refresh недоступен, цены ручные.
- Нет фонового шедулера. Обновление цен: кнопка + ленивый TTL (12ч).
- `/series` — обобщённый (`entity=capital|investments|investment:<id>|account:<id>|pocket:<id>`), гранулярность выводится из периода. Новые копилки/позиции появляются в селекторе автоматически.
- Выбор периода — и относительный (1М/3М/6М/1Г/Всё), И **абсолютный** (любой месяц любого года). Единый пикер месяца/года используется на «Операции» и «Обзоре» (данные уже в БД — это фильтр по дате). См. Amendment: Task 5.4 (бэк) + Task 6.4 (фронт).
- «Капитал» = счета+копилки+инвестиции (без долгов). Долги — отдельная мелкая аннотация `+lent`/`−borrowed`.
- График — лёгкий SVG без чарт-библиотеки; вести по навыку dataviz. UI-копирайт — русский.
- Следовать паттернам: async-роутеры с `Depends(get_session)`, сервисы в `app/*.py`, схемы pydantic `ConfigDict(from_attributes=True)`; фронт — `api.get/post/patch/del`, `useQuery`, токены `border-line/bg-srf/bg-srf2/text-dim/text-ink/bg-accent`, `maskMoney` для сумм (срез 4).
- Тесты: backend pytest async (фикстуры `session`/`client`), frontend vitest. Коммиты частые, по задаче.

---

## Фаза 1 — Модель, миграция, fx USD

### Task 1.1: Модели `Investment` и `InvestmentValueLog`

**Files:**
- Modify: `api/app/models.py` (добавить два класса в конец)
- Test: `api/tests/test_models_slice5.py`

**Interfaces:**
- Produces: `Investment(id, kind, name, currency, ticker, quantity: Decimal|None, cost_minor, unit_price_minor, value_minor, price_source, last_priced_at, alert_price_minor, is_active, created_at, note)`; `InvestmentValueLog(id, investment_id, at, value_minor, cost_minor, value_base_minor)`.

- [ ] **Step 1: Failing test**
```python
# api/tests/test_models_slice5.py
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import select
from app.models import Investment, InvestmentValueLog

async def test_investment_persists(session):
    inv = Investment(kind="stock", name="Apple", currency="USD", ticker="AAPL",
                     quantity=Decimal("3.5"), cost_minor=50000, unit_price_minor=20000,
                     value_minor=70000, price_source="auto")
    session.add(inv); await session.commit()
    got = (await session.scalars(select(Investment))).one()
    assert got.ticker == "AAPL" and got.quantity == Decimal("3.5") and got.value_minor == 70000
    assert got.price_source == "auto" and got.is_active is True

async def test_value_log_persists(session):
    inv = Investment(kind="cs_cases", name="CS cases", currency="USD",
                     cost_minor=95300, value_minor=92729, price_source="manual")
    session.add(inv); await session.commit()
    log = InvestmentValueLog(investment_id=inv.id, at=datetime.now(timezone.utc),
                             value_minor=92729, cost_minor=95300, value_base_minor=85000)
    session.add(log); await session.commit()
    assert (await session.scalars(select(InvestmentValueLog))).one().value_base_minor == 85000
```
- [ ] **Step 2: Run — expect FAIL** (`ImportError: Investment`). `cd api && pytest tests/test_models_slice5.py -v`
- [ ] **Step 3: Implement** (append to `api/app/models.py`; follow existing column style):
```python
class Investment(Base):
    __tablename__ = "investments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(Text)                       # stock | cs_cases | other
    name: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    ticker: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    cost_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    unit_price_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    value_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    price_source: Mapped[str] = mapped_column(Text, default="manual")   # auto | manual
    last_priced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    alert_price_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    note: Mapped[str] = mapped_column(Text, default="")

class InvestmentValueLog(Base):
    __tablename__ = "investment_value_log"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    investment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investments.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    value_minor: Mapped[int] = mapped_column(BigInteger)
    cost_minor: Mapped[int] = mapped_column(BigInteger)
    value_base_minor: Mapped[int] = mapped_column(BigInteger)
```
Добавить импорт `func` в шапку: `from sqlalchemy import (... func ...)`.
- [ ] **Step 4: Run — expect PASS**
- [ ] **Step 5: Commit** — `git commit -am "feat: модели investments + investment_value_log"`

### Task 1.2: Миграция 0005

**Files:**
- Create: `api/alembic/versions/0005_investments.py`
- Test: `api/tests/test_models_slice5.py` (расширить: применяется на реальной БД — покрывается фикстурой `session` create_all; для alembic — smoke ниже)

**Interfaces:** Consumes: модели из 1.1. Produces: таблицы в БД под номером ревизии `0005`, `down_revision="0004"`.

- [ ] **Step 1:** Скопировать структуру из `0004_debt_account.py` (up/down), в `upgrade()` — `op.create_table("investments", ...)` и `"investment_value_log"` с колонками из 1.1 (типы: `sa.BigInteger`, `sa.Text`, `sa.String(3)`, `sa.Numeric(18,8)`, `postgresql.UUID`, `sa.DateTime(timezone=True)`, `sa.Boolean`). FK `investment_value_log.investment_id → investments.id ondelete=CASCADE`. `downgrade()` — `op.drop_table` в обратном порядке.
- [ ] **Step 2:** Применить на dev-БД: `docker compose exec api alembic upgrade head` → ожидать `Running upgrade 0004 -> 0005`.
- [ ] **Step 3:** Проверить `docker compose exec db psql -U finance -c '\d investments'`.
- [ ] **Step 4: Commit** — `git commit -am "feat: миграция 0005 investments"`

### Task 1.3: `fx` USD→EUR

**Files:**
- Modify: `api/app/fx.py`
- Test: `api/tests/test_fx.py` (добавить кейсы; существующие UAH/EUR не менять)

**Interfaces:** Produces: `to_eur_minor(amount, "USD", on) -> (base_eur_minor, rate_usd_per_eur)`; helper `_fetch_uah_per_usd(d) -> Decimal`.

- [ ] **Step 1: Failing test** (добавить в `test_fx.py`):
```python
async def test_usd_cross_via_nbu(monkeypatch):
    async def eur(d): return Decimal("45.00")   # UAH за 1 EUR
    async def usd(d): return Decimal("41.00")   # UAH за 1 USD
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", eur)
    monkeypatch.setattr(fx, "_fetch_uah_per_usd", usd)
    fx._cache.clear()
    base, rate = await fx.to_eur_minor(10000, "USD", date(2026, 8, 5))  # 100 USD
    assert rate == Decimal("45.00") / Decimal("41.00")                  # USD за 1 EUR
    assert base == round(10000 / (Decimal("45.00")/Decimal("41.00")))   # ≈ 9111 (91.11 €)
```
- [ ] **Step 2: Run — expect FAIL** (`валюта USD не поддерживается`)
- [ ] **Step 3: Implement** — добавить USD-ветку и helper (не трогая UAH-путь):
```python
async def _fetch_uah_per_usd(d: date) -> Decimal:
    return await _fetch_uah_per("USD", d)     # см. ниже

async def _fetch_uah_per(valcode: str, d: date) -> Decimal:
    params = {"valcode": valcode, "date": d.strftime("%Y%m%d"), "json": ""}
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(NBU_URL, params=params); r.raise_for_status()
            return Decimal(str(r.json()[0]["rate"]))
    except (httpx.HTTPError, KeyError, IndexError) as e:
        raise FxUnavailable(f"НБУ недоступен: {e}") from e
```
Переписать `_fetch_uah_per_eur` через `_fetch_uah_per("EUR", d)` (сигнатура/поведение те же — существующий monkeypatch на `_fetch_uah_per_eur` продолжит работать). В `to_eur_minor` добавить:
```python
    if currency == "USD":
        key = ("USD", on)
        if key not in _cache:
            uah_eur = _cache.get(("EURx", on)) or await _fetch_uah_per_eur(on)
            _cache[("EURx", on)] = uah_eur
            _cache[key] = uah_eur / await _fetch_uah_per_usd(on)     # USD за EUR
        rate = _cache[key]
        base = (Decimal(amount_minor) / rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return int(base), rate
```
Заменить строку `if currency != "UAH": raise ...` на: обработать UAH как раньше, USD — выше, иначе `raise FxUnavailable(f"валюта {currency} не поддерживается")`.
- [ ] **Step 4: Run — expect PASS** (весь `test_fx.py`, включая старые)
- [ ] **Step 5: Commit** — `git commit -am "feat: fx USD→EUR через кросс НБУ"`

---

## Фаза 2 — Провайдер котировок и обновление

### Task 2.1: `QuoteProvider` + Finnhub (батч) + config

**Files:**
- Create: `api/app/quotes.py`
- Modify: `api/app/config.py` (добавить `finnhub_api_key: str = ""`)
- Test: `api/tests/test_quotes.py`

**Interfaces:** Produces: `class QuoteProvider(Protocol): async def fetch_quotes(symbols: list[str]) -> dict[str, int]` (цена в минорных целых валюты инструмента); `FinnhubProvider`; `get_provider() -> QuoteProvider | None` (None если ключа нет); `class QuoteError(Exception)`.

- [ ] **Step 1: Failing test:**
```python
# api/tests/test_quotes.py
import httpx, pytest
from app.quotes import FinnhubProvider, QuoteError

async def test_fetch_quotes_batch(monkeypatch):
    seen = []
    async def handler(request):
        seen.append(dict(request.url.params)["symbol"])
        return httpx.Response(200, json={"c": 195.12})   # current price
    prov = FinnhubProvider(api_key="k", transport=httpx.MockTransport(handler))
    out = await prov.fetch_quotes(["AAPL", "MSFT"])
    assert out == {"AAPL": 19512, "MSFT": 19512} and set(seen) == {"AAPL", "MSFT"}

async def test_fetch_quotes_partial_failure(monkeypatch):
    async def handler(request):
        sym = dict(request.url.params)["symbol"]
        if sym == "BAD": return httpx.Response(429)
        return httpx.Response(200, json={"c": 10.0})
    prov = FinnhubProvider(api_key="k", transport=httpx.MockTransport(handler))
    out = await prov.fetch_quotes(["AAPL", "BAD"])
    assert out == {"AAPL": 1000}          # BAD пропущен, не падаем
```
- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement `api/app/quotes.py`:**
```python
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol
import httpx
from app.config import settings

class QuoteError(Exception): ...

class QuoteProvider(Protocol):
    async def fetch_quotes(self, symbols: list[str]) -> dict[str, int]: ...

class FinnhubProvider:
    URL = "https://finnhub.io/api/v1/quote"
    def __init__(self, api_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self._key = api_key; self._transport = transport
    async def fetch_quotes(self, symbols: list[str]) -> dict[str, int]:
        out: dict[str, int] = {}
        async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
            for sym in symbols:                       # Finnhub: 1 символ/запрос, батчим клиентом
                try:
                    r = await c.get(self.URL, params={"symbol": sym, "token": self._key})
                    r.raise_for_status()
                    price = r.json().get("c")
                    if price:
                        out[sym] = int((Decimal(str(price)) * 100).quantize(Decimal(1), ROUND_HALF_UP))
                except (httpx.HTTPError, ValueError):
                    continue                          # частичный успех
        return out

def get_provider() -> QuoteProvider | None:
    return FinnhubProvider(settings.finnhub_api_key) if settings.finnhub_api_key else None
```
Добавить в `config.py`: `finnhub_api_key: str = ""`.
- [ ] **Step 4: Run — expect PASS**
- [ ] **Step 5: Commit** — `git commit -am "feat: QuoteProvider + FinnhubProvider (батч, частичный успех)"`
- [ ] **Step 6 (секрет, вне git):** записать ключ в gitignored env. Проверить `env/` и docker-compose; добавить `FINNHUB_API_KEY=<ключ>` в локальный env-файл api (уточнить у пользователя key vs secret — строка похожа на склейку двух токенов). **Не коммитить.**

### Task 2.2: Сервис refresh (персист цены + лог + пересчёт value)

**Files:**
- Create: `api/app/investments_service.py`
- Test: `api/tests/test_investments_service.py`

**Interfaces:** Produces: `async def refresh_prices(s, provider) -> dict` → `{"updated": int, "failed": [ticker], "alerts": [investment_id]}`. Для `stock`: тянет по `ticker`, пишет `unit_price_minor`, `value_minor = round(quantity*unit_price)`, `last_priced_at=now`, аппендит `InvestmentValueLog` (с `value_base_minor` через `fx`). `manual` — пропускает.

- [ ] **Step 1: Failing test:**
```python
# api/tests/test_investments_service.py
from decimal import Decimal
from sqlalchemy import select
from app.models import Investment, InvestmentValueLog
from app import investments_service as svc

class FakeProvider:
    def __init__(self, quotes): self.quotes = quotes
    async def fetch_quotes(self, symbols): return {s: self.quotes[s] for s in symbols if s in self.quotes}

async def test_refresh_updates_stock_and_logs(session, monkeypatch):
    async def fake_fx(amount, cur, on): return amount, Decimal(1)   # USD==EUR для теста
    monkeypatch.setattr(svc.fx, "to_eur_minor", fake_fx)
    inv = Investment(kind="stock", name="Apple", currency="USD", ticker="AAPL",
                     quantity=Decimal("2"), cost_minor=30000, price_source="auto")
    session.add(inv); await session.commit()
    res = await svc.refresh_prices(session, FakeProvider({"AAPL": 20000}))   # 200.00
    await session.refresh(inv)
    assert inv.unit_price_minor == 20000 and inv.value_minor == 40000        # 2*200
    assert res["updated"] == 1 and res["failed"] == []
    assert (await session.scalars(select(InvestmentValueLog))).one().value_base_minor == 40000

async def test_refresh_reports_failed(session, monkeypatch):
    monkeypatch.setattr(svc.fx, "to_eur_minor", lambda a, c, o: (a, Decimal(1)))
    inv = Investment(kind="stock", name="X", currency="USD", ticker="ZZZZ",
                     quantity=Decimal("1"), price_source="auto")
    session.add(inv); await session.commit()
    res = await svc.refresh_prices(session, FakeProvider({}))
    assert res["updated"] == 0 and res["failed"] == ["ZZZZ"]
```
- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement** `investments_service.py` (`refresh_prices`): собрать активные `stock` c `ticker`, `provider.fetch_quotes([tickers])`, по каждому: если цена есть — обновить поля, `value = int(Decimal(qty)*price)`, `base,_ = await fx.to_eur_minor(value, currency, date.today())`, добавить лог, если `alert_price_minor` пересечён — добавить в `alerts`; если цены нет — в `failed`. `await s.commit()`; вернуть словарь. Импортировать `from app import fx`, `from datetime import date, datetime, timezone`.
- [ ] **Step 4: Run — expect PASS**
- [ ] **Step 5: Commit** — `git commit -am "feat: refresh_prices — персист цены, лог стоимости, частичный успех"`

### Task 2.3: Роутер refresh + ленивый TTL

**Files:**
- Create: `api/app/routers/investments.py` (пока только refresh; CRUD добавит Task 3.1)
- Modify: `api/app/main.py` (`app.include_router(investments.router)`)
- Test: `api/tests/test_investments_api.py`

**Interfaces:** Produces: `POST /investments/refresh-prices` → `{updated, failed, alerts}` (503 если провайдер не сконфигурирован? — нет: 200 с `updated=0` и полем `provider: null`). Consumes: `investments_service.refresh_prices`, `quotes.get_provider`.

- [ ] **Step 1: Failing test:**
```python
# api/tests/test_investments_api.py
from app import quotes
async def test_refresh_endpoint(client, session, monkeypatch):
    class P:
        async def fetch_quotes(self, syms): return {"AAPL": 15000}
    monkeypatch.setattr(quotes, "get_provider", lambda: P())
    from app.models import Investment
    from decimal import Decimal
    inv = Investment(kind="stock", name="Apple", currency="USD", ticker="AAPL",
                     quantity=Decimal("1"), price_source="auto"); session.add(inv); await session.commit()
    monkeypatch.setattr("app.investments_service.fx.to_eur_minor",
                        lambda a, c, o: (a, __import__("decimal").Decimal(1)))
    r = await client.post("/investments/refresh-prices")
    assert r.status_code == 200 and r.json()["updated"] == 1

async def test_refresh_no_provider(client, session, monkeypatch):
    monkeypatch.setattr(quotes, "get_provider", lambda: None)
    r = await client.post("/investments/refresh-prices")
    assert r.status_code == 200 and r.json()["provider"] is None
```
- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement** router:
```python
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app import quotes, investments_service as svc
from app.db import get_session
router = APIRouter(prefix="/investments", tags=["investments"])

@router.post("/refresh-prices")
async def refresh_prices(s: AsyncSession = Depends(get_session)):
    prov = quotes.get_provider()
    if prov is None:
        return {"updated": 0, "failed": [], "alerts": [], "provider": None}
    res = await svc.refresh_prices(s, prov); res["provider"] = "finnhub"; return res
```
Зарегистрировать в `main.py`. Ленивый TTL реализуется на фронте (Task 4.3) — дёргает refresh, если `max(last_priced_at)` старше 12ч; серверный вызов идемпотентен.
- [ ] **Step 4: Run — expect PASS**
- [ ] **Step 5: Commit** — `git commit -am "feat: POST /investments/refresh-prices"`

---

## Фаза 3 — CRUD, автоподсказка, импорт

### Task 3.1: Схемы + CRUD инвестиций

**Files:**
- Modify: `api/app/schemas.py` (добавить `InvestmentIn/Patch/Out`)
- Modify: `api/app/routers/investments.py` (list/create/patch/delete)
- Test: `api/tests/test_investments_api.py` (добавить)

**Interfaces:** Produces:
```python
class InvestmentIn(BaseModel):
    kind: str; name: str; currency: str = "USD"
    ticker: str | None = None; quantity: Decimal | None = None
    cost_minor: int = 0; value_minor: int = 0
    price_source: str = "manual"; alert_price_minor: int | None = None; note: str = ""
class InvestmentPatch(BaseModel):
    name: str | None = None; ticker: str | None = None; quantity: Decimal | None = None
    cost_minor: int | None = None; value_minor: int | None = None
    alert_price_minor: int | None = None; is_active: bool | None = None; note: str | None = None
class InvestmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID; kind: str; name: str; currency: str; ticker: str | None
    quantity: Decimal | None; cost_minor: int; unit_price_minor: int | None
    value_minor: int; price_source: str; last_priced_at: datetime | None
    alert_price_minor: int | None; is_active: bool; note: str
```
Эндпоинты: `GET /investments`→`list[InvestmentOut]`; `POST`→201; `PATCH /{id}`; `DELETE /{id}`→204. На create/patch `value_minor` вручную — писать лог (`InvestmentValueLog` через `fx`) при изменении value, чтобы история пополнялась и для manual. Импорт `Decimal` в schemas.

- [ ] **Step 1: Failing test** — create/list/patch/delete + что manual-изменение value пишет лог:
```python
async def test_crud_investment(client, session):
    r = await client.post("/investments", json={"kind":"cs_cases","name":"CS cases",
        "currency":"USD","cost_minor":95300,"value_minor":92729})
    assert r.status_code == 201; iid = r.json()["id"]
    assert (await client.get("/investments")).json()[0]["name"] == "CS cases"
    r = await client.patch(f"/investments/{iid}", json={"value_minor": 90000})
    assert r.json()["value_minor"] == 90000
    assert (await client.delete(f"/investments/{iid}")).status_code == 204
```
- [ ] **Step 2–5:** Реализовать по образцу `routers/pockets.py` (валидация `kind in {stock,cs_cases,other}`, 404 если нет). Прогнать, коммит `feat: CRUD /investments`.

### Task 3.2: Автоподсказка тикера

**Files:** Modify `api/app/quotes.py` (+`symbol_search`), `api/app/routers/investments.py` (+эндпоинт). Test: `test_investments_api.py`.

**Interfaces:** Produces: `FinnhubProvider.search(q) -> list[{ticker,name,currency}]`; `GET /investments/symbol-search?q=` → тот же список (пусто, если провайдера нет).

- [ ] **Steps:** TDD с `MockTransport` (Finnhub `/search?q=`). Эндпоинт зовёт `get_provider().search(q)`; `None`→`[]`. Прогнать, коммит `feat: автоподсказка тикера`.

### Task 3.3: Импорт кейсов

**Files:** Modify `api/app/routers/investments.py` (+`POST /investments/import-cases`). Test: `test_investments_api.py`.

**Interfaces:** Consumes JSON вида `{"rows":[{"name","priceBuy","quantity"}],"currency":"USD"}`. Produces: создаёт/обновляет позицию `kind=cs_cases` с `cost_minor = round(Σ priceBuy*quantity*100)`; `value_minor` не трогает (текущей цены в файле нет). 422 при битом JSON.

- [ ] **Step 1: Failing test** (с образцом из `.context`):
```python
async def test_import_cases(client, session):
    payload = {"rows":[{"name":"Fracture Case","priceBuy":0.75,"quantity":387},
                       {"name":"Clutch Case","priceBuy":1,"quantity":108}],"currency":"USD"}
    r = await client.post("/investments/import-cases", json=payload)
    assert r.status_code == 200
    inv = (await client.get("/investments")).json()[0]
    assert inv["kind"] == "cs_cases" and inv["cost_minor"] == round((0.75*387 + 1*108)*100)
```
- [ ] **Step 2–5:** Реализовать; повторный импорт обновляет ту же позицию `cs_cases` (по `kind`, одна агрегированная). Прогнать, коммит `feat: импорт кейсов из CS-тула`.

---

## Фаза 4 — Вход в «Всего» и страница «Инвестиции»

### Task 4.1: `/summary` учитывает инвестиции

**Files:** Modify `api/app/routers/summary.py`. Test: `api/tests/test_summary_api.py` (добавить).

**Interfaces:** Produces: в ответ `/summary` добавить `"investments": {"cost_base_minor", "value_base_minor", "count"}` (сумма по активным позициям, конверт USD→EUR через `fx`; при `FxUnavailable` — 503 как для `display`). `balance_base_minor` НЕ меняем (капитал считается на фронте/в `/series`); «Всего» на Пульте = `balance_base_minor + investments.value_base_minor`.

- [ ] **Step 1: Failing test** — позиция USD попадает в `summary["investments"]["value_base_minor"]` (мок `fx`).
- [ ] **Step 2–5:** Реализовать агрегат (одна выборка `select(func.sum...)` по `Investment.is_active`, конверт по валютам; кэш `fx` в рамках запроса). Коммит `feat: инвестиции в /summary`.

### Task 4.2: Фронт — типы + страница «Инвестиции» (KPI + таблица)

**Files:**
- Modify: `web/src/api/client.ts` (тип `Investment`, эндпоинты)
- Create: `web/src/pages/Investments.tsx`
- Modify: `web/src/App.tsx` (route `/investments`), `web/src/lib/money.ts` не трогаем
- Test: `web/src/pages/investments.test.ts` (юнит на форматтер KPI/P&L, чистая функция)

**Interfaces:** Produces тип:
```ts
export type Investment = {
  id:string; kind:string; name:string; currency:string; ticker:string|null;
  quantity:number|null; cost_minor:number; unit_price_minor:number|null;
  value_minor:number; price_source:string; last_priced_at:string|null;
  alert_price_minor:number|null; is_active:boolean; note:string;
};
```
Функция P&L (тестируемая, вынести в `web/src/lib/pnl.ts`):
```ts
export function pnl(cost:number, value:number){ const abs=value-cost;
  const pct = cost ? (abs/cost)*100 : 0; return { abs, pct }; }
```
- [ ] **Step 1: Failing test** `web/src/lib/pnl.test.ts`: `pnl(95300,92729)` → `{abs:-2571, pct≈-2.7}`.
- [ ] **Step 2: Run fail. Step 3:** реализовать `pnl.ts`. **Step 4: pass.**
- [ ] **Step 5:** Страница `Investments.tsx` по образцу `Accounts.tsx`: `useQuery(["investments"])`, KPI-плитки (Вложено/Сейчас/P&L — `maskMoney` + `pnl`), таблица позиций (иконка по kind, название, кол-во, цена сейчас, вложено, стоимость, P&L%), индикатор «устарело» если `last_priced_at` старше 24ч. Кнопки «Добавить», «Обновить цены», «Импорт». Токены `border-line/bg-srf/text-dim`.
- [ ] **Step 6: Commit** — `git commit -am "feat: страница Инвестиции (KPI + таблица)"`

### Task 4.3: Модалка + refresh/импорт + ленивый TTL

**Files:** Create `web/src/components/InvestmentModal.tsx`; Modify `Investments.tsx`. Test: vitest на форму (парсинг ввода).

**Interfaces:** Модалка: тип позиции → поля (акция: тикер с автоподсказкой `GET /investments/symbol-search`, кол-во, цена покупки; кейсы/прочее: название, вложено, стоимость). Сохранение `POST/PATCH /investments`, инвалидация `["investments","summary"]`. Кнопка «Обновить цены» → `POST /investments/refresh-prices` + toast результата (`updated/failed`). Импорт: `<input type=file>` → читает JSON → `POST /investments/import-cases`. Ленивый TTL: в `Investments.tsx` `useEffect`, если `max(last_priced_at) > 12ч` — тихий `refresh-prices` один раз.
- [ ] Реализовать по образцу `PocketModal.tsx`/`DebtModal.tsx`. Коммит `feat: модалка инвестиции + обновление цен + импорт`.

### Task 4.4: Пульт + «Всего» + навигация

**Files:** Modify `web/src/pages/Pult.tsx` (виджет «Инвестиции»: стоимость + P&L, под `hideBalance`), `web/src/components/Sidebar.tsx` и `web/src/components/BottomNav.tsx`/`MoreSheet.tsx` (пункт «Инвестиции» из «Скоро» → активный), «Всего» = `balance_base_minor + investments.value_base_minor`. Test: vitest формат виджета.
- [ ] Реализовать; `maskMoney` для сумм. Прогнать все фронт-тесты. Коммит `feat: Инвестиции на Пульте, в Всего и навигации`.

---

## Фаза 5 — Серии и бэкфилл

### Task 5.1: Сервис серий из транзакций (running-sum)

**Files:** Create `api/app/series_service.py`. Test: `api/tests/test_series.py`.

**Interfaces:** Produces: `async def account_series(s, account_id, since, until, step) -> list[{"at":date,"value_base_minor":int}]` — накопительный баланс по `Transaction.amount_base_minor` до каждой точки. `pocket_series` = то же (копилка — это account). `capital_series` = сумма по всем активным счетам+копилкам + инвест-серия (из 5.2). Гранулярность `step` (`day|week|month`) выводится из периода в роутере.

- [ ] **Step 1: Failing test** — на фикстуре из 3 транзакций с разными датами running-sum даёт верные точки по месяцам. (Использовать `test_backfill.py` как образец работы с транзакциями/датами.)
- [ ] **Step 2–5:** Реализовать оконной суммой: выбрать транзакции ≤ каждой границы; проще — одна выборка всех `(occurred_at, amount_base_minor)` до `until`, затем в Python накопить по сетке дат. Коммит `feat: серии балансов из транзакций`.

### Task 5.2: Инвест-серии из лога + склейка «Капитал»

**Files:** Modify `api/app/series_service.py`. Test: `test_series.py` (добавить).

**Interfaces:** Produces: `investment_series(s, investment_id|None, grid)` — из `InvestmentValueLog.value_base_minor`, forward-fill по сетке (между записями держим последнее значение). `investments_series` = сумма по всем. `capital_series` = `account/pocket running-sum (все)` + `investments_series` на той же сетке. Определение капитала — БЕЗ долгов (Global Constraints).
- [ ] TDD: лог из 2 записей → forward-fill даёт ровные точки; капитал = сумма счётной и инвест-серии. Коммит `feat: инвест-серии + капитал (склейка)`.

### Task 5.3: Роутер `/series`

**Files:** Create `api/app/routers/series.py`; Modify `main.py`. Test: `test_series.py`.

**Interfaces:** `GET /series?entity=<sel>&period=<1m|3m|6m|1y|all>` → `[{at, value_base_minor, cost_base_minor?}]`. `entity`: `capital|investments|investment:<id>|account:<id>|pocket:<id>`. `period`→(since,step): 1m→день, 3m/6m→неделя, 1y/all→месяц. 503 при `FxUnavailable`.
- [ ] TDD на 2-3 entity. Коммит `feat: GET /series (data-driven)`.

---

## Фаза 6 — Страница «Обзор»

### Task 6.1: Данные селектора + каркас «Обзор»

**Files:** Create `web/src/pages/Overview.tsx`; Modify `App.tsx` (route `/overview`), `Sidebar.tsx`/`MoreSheet.tsx` («Обзор» из «Скоро» → активный). Test: vitest — построение списка сущностей из данных.

**Interfaces:** Селектор строится из `accounts`+`pockets`+`investments` (data-driven): опции `Капитал`, `Инвестиции`, `↳ <позиция>`, `Копилки: ↳ <копилка>`. Периоды-табы `1М/3М/6М/1Г/Всё`. Состояние `{entity, period}` → `useQuery(["series",entity,period], () => api.get('/series?entity='+entity+'&period='+period))`.
- [ ] Реализовать каркас (без графика — плейсхолдер-заглушка «график ниже»). Коммит `feat: Обзор — селектор data-driven + периоды`.

### Task 6.2: SVG-график (по dataviz)

**Files:** Create `web/src/components/CapitalChart.tsx`. Test: `web/src/components/capitalChart.test.ts` (чистая функция построения path из точек).

**Interfaces:** Produces: `buildPath(points, w, h) -> {line:string, area:string, cost?:string}` (масштаб по min/max). Компонент рисует линию «стоимость» + пунктир «вложено» (если `cost_base_minor` есть), сетку, ось X (даты), точку последнего значения. Цвета/контраст — по навыку dataviz (светлая/тёмная).
- [ ] **ВАЖНО:** перед реализацией графика вызвать навык **dataviz** (цвета, оси, доступность). **Step 1:** тест `buildPath` на 3 точках даёт монотонный масштаб. Реализовать. Коммит `feat: SVG-график капитала (dataviz)`.

### Task 6.3: KPI + список под график

**Files:** Modify `Overview.tsx`. Test: vitest формат KPI.

**Interfaces:** KPI контекстны выбору (для инвест-сущностей — Вложено/Сейчас/P&L; для капитала/копилки — текущее значение + мелкая аннотация долгов `+lent`/`−borrowed` зелёным/красным из `/summary.debts`). Список под графиком: для «Инвестиции» — позиции, для «Копилки» — копилки, для «Капитал» — разбивка (счета+инвестиции). `maskMoney`.
- [ ] Реализовать. Прогнать все фронт-тесты. Коммит `feat: Обзор — KPI + контекстный список`.

---

## Фаза 7 — Интеграция и приёмка

### Task 7.1: Сквозная приёмка в живом приложении

**Files:** нет кода (проверка). 
- [ ] Поднятый стек (`:5173`/`:8000`), Playwright: добавить акцию (автоподсказка), импорт кейсов (образец), «Обновить цены», проверить P&L на Пульте и вход в «Всего», открыть «Обзор», переключить сущности/периоды, убедиться что новая копилка появляется в селекторе. Скриншоты в `.playwright-mcp/`. Зафиксировать наблюдения в `progress.md`.

---

## Фаза 8 — Наблюдаемость (lightweight)

### Task 8.1: Структурные логи вокруг провайдера/fx/refresh

**Files:** Create `api/app/obs.py` (хелпер `log_event(name, **fields)` — JSON в stdout + длительность через контекстный менеджер `timed(name)`); Modify `quotes.py`, `fx.py`, `investments_service.py`. Test: `api/tests/test_obs.py` (лог пишет JSON с полями).
- [ ] TDD: `timed` меряет длительность, `log_event` сериализует. Обернуть внешние вызовы (символы, длительность, успех/ошибка, кэш-хит). Коммит `feat: lightweight-наблюдаемость (структурные логи)`.

---

## Фаза 9 — Алерты (минимальные)

### Task 9.1: Порог + флаг на refresh + бейдж

**Files:** Modify `investments_service.py` (в `refresh_prices` при пересечении `alert_price_minor` — добавить `investment_id` в `alerts`, уже заложено в 2.2), `web/src/pages/Investments.tsx` (бейдж «алерт» на позиции, если сработало; порог задаётся в модалке — поле `alert_price_minor`). Test: `test_investments_service.py` (алерт срабатывает), vitest (бейдж).
- [ ] TDD: цена пересекла порог → в `alerts`. Фронт: бейдж + поле порога в модалке. Коммит `feat: минимальные алерты по цене`.

---

## Self-Review (checklist прогона автором)

- **Покрытие спеки:** §3 модель→T1.1/1.2; §4 fx→T1.3; §5 котировки→T2.1–2.3+3.2; §6 серии/капитал→T5.1–5.3; §7 импорт→T3.3; §8 UI→T4.2–4.4/6.1–6.3; §9 наблюдаемость→T8.1; §10 алерты→T9.1; «Всего»→T4.1/4.4. Пробелов нет.
- **Плейсхолдеры:** UI-задачи ссылаются на конкретные образцы (`Accounts.tsx`, `PocketModal.tsx`) с заданными интерфейсами/типами — не «сделать красиво», а конкретные поля/эндпоинты. Код-шаги фаз 1–2 и ключевые функции 5.x/6.2 приведены целиком.
- **Согласованность типов:** `InvestmentOut`↔`Investment`(ts) поля совпадают; `refresh_prices`→`{updated,failed,alerts}` используется в T2.3/9.1; `/series` форма `{at,value_base_minor,cost_base_minor?}` едина в 5.x/6.x.

## Порядок исполнения
Фазы строго по номерам (каждая — рабочее ПО). Наблюдаемость/алерты (8–9) — низший приоритет: если упрёмся в лимит, ядро (1–7) самодостаточно. Журнал прогресса — `.superpowers/sdd/2026-08-05-slice5/progress.md`.

---

## Amendment (2026-08-05): выбор произвольного месяца/года

Требование пользователя: и на «Операции», и в «Обзоре» — выбор любого месяца любого года (C24 отдаёт ~3 месяца за импорт, но история копится в БД → это фильтр по дате). Исполнять: **Task 5.4 сразу после 5.3**, **Task 6.4 сразу после 6.3**.

### Task 5.4: Абсолютный месяц — `/series` и `/transactions` (бэкенд)

**Files:**
- Modify: `api/app/routers/series.py` (парсинг `period=month:YYYY-MM`), `api/app/routers/transactions.py` (опц. `?month=YYYY-MM`)
- Test: `api/tests/test_series.py`, `api/tests/test_transactions_api.py`

**Interfaces:**
- `GET /series?entity=<sel>&period=month:2026-07` → точки за указанный календарный месяц (шаг — день). Границы месяца в UTC (переиспользовать логику `_month_bounds`/`_utc` из `summary.py`).
- `GET /transactions?month=2026-07` → только операции этого месяца; без параметра — прежнее поведение. Неверный формат → 422.

- [ ] **Step 1: Failing tests** — `/series?...&period=month:2026-07` возвращает точки в границах июля; `/transactions?month=2026-07` фильтрует; `period=month:xxxx` → 422.
- [ ] **Step 2: Run fail. Step 3:** распарсить `month:YYYY-MM` (валидация `^\d{4}-\d{2}$`), считать `(m_start, next_start)` и фильтровать `occurred_at`. **Step 4: pass. Step 5:** commit `feat: абсолютный месяц в /series и /transactions`.

### Task 6.4: Пикер месяца/года — «Операции» + «Обзор» (фронт)

**Files:**
- Create: `web/src/components/MonthYearPicker.tsx`
- Modify: `web/src/pages/Transactions.tsx`, `web/src/pages/Overview.tsx`
- Test: `web/src/components/monthYearPicker.test.ts` (чистая функция навигации)

**Interfaces:**
- `MonthYearPicker({ value:string /* 'YYYY-MM' */, onChange:(ym:string)=>void })` — «‹ Июль 2026 ›» + выпадашка выбора месяца и года (любой год). Чистая функция `shiftMonth(ym, delta): string` (декабрь→январь со сменой года) — вынести и покрыть тестом.
- «Операции»: состояние выбранного месяца (дефолт — текущий) → `useQuery(["transactions",ym], () => api.get('/transactions?month='+ym))`; стрелки листают месяцы. Токены `border-line/bg-srf/text-dim`.
- «Обзор»: в селекторе периода добавить режим «Месяц» — тот же `MonthYearPicker` → `/series?period=month:'+ym`. Относительные периоды 1М/3М/6М/1Г/Всё остаются.

- [ ] **Step 1: Failing test** — `shiftMonth("2026-12", 1) === "2027-01"`, `shiftMonth("2026-01", -1) === "2025-12"`.
- [ ] **Step 2: fail. Step 3:** реализовать `shiftMonth` + компонент по образцу существующих (модалки/`Accounts.tsx`); интегрировать в обе страницы. **Step 4:** прогнать `npx vitest run`. **Step 5:** commit `feat: пикер месяца/года на Операциях и Обзоре`.
