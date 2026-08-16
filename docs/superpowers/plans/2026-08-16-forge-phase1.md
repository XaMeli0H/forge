# Forge · Фаза 1 — каркас, финансы-табло, Утренний счёт

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** превратить Forge из приложения учёта финансов в экосистему эффективности: навигация из ≤8 пунктов с финансами в одном разделе, Пульт-«Утренний счёт» со счётом метрик, ходом дня, обязательствами и стриком.

**Architecture:** финансовые данные не трогаем — поверх них появляется слой «счёта». Авто-метрики считаются из существующих транзакций чистыми функциями в `api/app/metrics_calc.py` и отдаются одной ручкой `/metrics`; сущности слоя (`Metric`, `Move`, `Obligation`, `DailyVisit`) добавляются миграцией 0010, существующая `Goal` расширяется каскадом и фильтром вместо второй таблицы целей. Фронт: `/finance` становится layout-роутом с подменю, старые пути редиректят на новые.

**Tech Stack:** FastAPI · SQLAlchemy 2 (async) · Alembic · Postgres · React 19 · react-router-dom 7 · TanStack Query 5 · Tailwind CSS 4 · Vite · pytest · vitest · oxlint

**Spec:** `/Users/ruslan/Projects/finance/SPEC.md` (скопировать в корень репозитория как `SPEC.md` первым шагом Task 1)

## Global Constraints

- Язык интерфейса — русский. Тон прямой, без смайлов и сюсюканья. Тексты-примеры из спеки использовать **дословно**.
- Тёмная тема сохраняется. Зелёный (`text-accent`) = выигрыш, красный (`text-neg`) = проигрыш/перегруз.
- Валюта — EUR. Деньги в БД — целые минорные единицы.
- Таймзона пользователя — **Europe/Berlin**. Всё, что «сегодня»/«день», считается в ней.
- Никакой геймификации ради геймификации: без очков, уровней, аватаров.
- Ничего не удалять безвозвратно из-за миграций.
- Подтверждающие диалоги — только при необратимом действии или нарушении лимита.
- Пульт читается на 390px без горизонтального скролла.
- Гейты после каждой задачи: `cd api && uv run pytest -q`, `cd web && npx tsc --noEmit && npx vitest run && npx oxlint src && npm run build`.
- Новых предупреждений oxlint быть не должно (базовая линия — 6 предупреждений в `src/settings/SettingsContext.tsx`).

## Принятые решения (спека молчала — решено по §9 «решай сам»)

1. **Цель одна, а не две.** Существующая `Goal` (накопительная, привязана к копилке) расширяется полями каскада и фильтра, а не дублируется второй таблицей. Причина: §2 задаёт один раздел `/goals`, а накопительная цель — это цель в сфере «Финансы». `target_minor` становится **nullable**: у целей без денег прогресс-бар заменяется каскадом.
2. **Задачи и заметки только убираются из навигации.** В проде 0 задач и 0 заметок — миграция данных холостая. Страницы и API остаются доступны по прямому URL как архив, `legacy_*` таблицы не заводятся: переносить нечего, а лишняя миграция — лишний риск (§8 «ничего не терять» соблюдён).
3. **Обязательства делаются сразу настоящими,** без заглушки-счётчика (§4.7 её разрешает). Заглушку пришлось бы переписывать в Фазе 2, а полноценная версия немногим больше.
4. **Копилки не выносятся отдельным пунктом подменю** — они внутри «Счетов», как сейчас. Список подменю в §2 индикативный.
5. **Лимит обязательств проверяется в транзакции БД**, а не только в UI: счёт активных берётся `SELECT … FOR UPDATE` перед вставкой.

---

## Файловая структура

**Бэкенд, создаётся:**
- `api/app/metrics_calc.py` — чистые вычисления авто-метрик, без БД-сессии в сигнатурах результата
- `api/app/metrics_service.py` — сбор значений метрик из БД поверх `metrics_calc`
- `api/app/streak.py` — чистая логика стрика (последовательность дат → длина и рекорд)
- `api/app/routers/metrics.py`, `api/app/routers/moves.py`, `api/app/routers/obligations.py`, `api/app/routers/visits.py`
- `api/alembic/versions/0010_efficiency_layer.py`

**Бэкенд, меняется:**
- `api/app/models.py` — `Metric`, `Move`, `Obligation`, `DailyVisit`; расширение `Goal`
- `api/app/schemas.py` — схемы новых сущностей, `GoalIn`/`GoalOut`/`GoalPatch`
- `api/app/routers/goals.py` — каскад и фильтр 4 вопросов
- `api/app/goals_calc.py` — `pct`/`remaining` при `target_minor is None`
- `api/app/seed.py` — стартовые метрики
- `api/app/main.py` — регистрация роутеров

**Фронт, создаётся:**
- `web/src/pages/Finance.tsx` — layout с подменю и `<Outlet/>`
- `web/src/pages/Obligations.tsx`
- `web/src/components/Celebration.tsx`, `web/src/components/MetricCard.tsx`, `web/src/components/MoveCard.tsx`, `web/src/components/GoalFilterDialog.tsx`
- `web/src/lib/metrics.ts` (+ тест) — «зелёная/догоняешь» и позиция соперника на шкале
- `web/src/lib/goalFilter.ts` (+ тест) — какие вопросы провалены и текст приговора

**Фронт, меняется:**
- `web/src/pages/Pult.tsx` — переписывается целиком
- `web/src/pages/Goals.tsx` — каскад и фильтр
- `web/src/App.tsx` — вложенные роуты и редиректы
- `web/src/lib/nav.ts` (+ тест) — 4 пункта
- `web/src/api/client.ts` — типы

---

### Task 1: Спека в репозиторий, модели и миграция 0010

**Files:**
- Create: `SPEC.md` (копия из `/Users/ruslan/Projects/finance/SPEC.md`)
- Create: `api/alembic/versions/0010_efficiency_layer.py`
- Modify: `api/app/models.py`
- Test: `api/tests/test_models_efficiency.py`

**Interfaces:**
- Produces: модели `Metric`, `Move`, `Obligation`, `DailyVisit`; поля `Goal.sphere`, `Goal.year_vision`, `Goal.quarter_milestone`, `Goal.week_target`, `Goal.metric_id`, `Goal.filter_has_score`, `Goal.filter_long_horizon`, `Goal.filter_matches_values`, `Goal.filter_uses_top_talents`, `Goal.filter_override_conscious`, `Goal.last_progress_at`, `Goal.alt_paths`; `Goal.target_minor` становится nullable.

- [ ] **Step 1: Скопировать спеку в репозиторий**

```bash
cp /Users/ruslan/Projects/finance/SPEC.md SPEC.md
```

- [ ] **Step 2: Написать падающий тест модели**

`api/tests/test_models_efficiency.py`:

```python
from datetime import date, datetime, timezone

from sqlalchemy import select

from app.models import DailyVisit, Goal, Metric, Move, Obligation


async def test_metric_roundtrip(session) -> None:
    m = Metric(title="Норма сбережений", unit="%", source="finance_auto",
               auto_kind="savings_rate", my_value=None,
               rival_kind="target", rival_label="таргет 20%", rival_value=20,
               direction="higher_wins", sort_order=1)
    session.add(m)
    await session.commit()
    got = (await session.scalars(select(Metric))).one()
    assert got.direction == "higher_wins" and got.rival_value == 20


async def test_goal_cascade_fields_default_empty(session) -> None:
    g = Goal(title="Отпуск", sphere="Финансы", year_vision="жить без кредитов")
    session.add(g)
    await session.commit()
    got = (await session.scalars(select(Goal))).one()
    assert got.target_minor is None          # цель без денег — законна
    assert got.quarter_milestone == "" and got.week_target == ""
    assert got.alt_paths == []
    assert got.filter_override_conscious is False


async def test_move_one_per_day(session) -> None:
    g = Goal(title="Цель", sphere="Тело", year_vision="бег 10 км")
    session.add(g)
    await session.commit()
    session.add(Move(date=date(2026, 8, 16), goal_id=g.id, title="Пробежка"))
    await session.commit()
    got = (await session.scalars(select(Move))).one()
    assert got.done is False and got.done_at is None


async def test_obligation_and_visit(session) -> None:
    session.add(Obligation(title="Ревью кода Ромы",
                           taken_at=datetime(2026, 8, 16, tzinfo=timezone.utc)))
    session.add(DailyVisit(date=date(2026, 8, 16)))
    await session.commit()
    assert (await session.scalars(select(Obligation))).one().released_at is None
    assert (await session.scalars(select(DailyVisit))).one().date == date(2026, 8, 16)
```

- [ ] **Step 3: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_models_efficiency.py -q`
Expected: FAIL — `ImportError: cannot import name 'Metric'`

- [ ] **Step 4: Добавить модели в `api/app/models.py`**

В конец файла:

```python
class Metric(Base):
    """Метрика на табло. Значение хранится в единицах `unit` (%, €, шт),
    поэтому Numeric, а не минорные целые: проценты деньгами не являются."""
    __tablename__ = "metrics"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(Text, default="manual")      # manual | finance_auto
    auto_kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    my_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    rival_kind: Mapped[str] = mapped_column(Text, default="target")  # target|prev_period|benchmark|custom
    rival_label: Mapped[str] = mapped_column(Text, default="")
    rival_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    direction: Mapped[str] = mapped_column(Text, default="higher_wins")   # higher_wins | lower_wins
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Move(Base):
    """Ход дня. Один активный ход на дату — уникальность на уровне БД."""
    __tablename__ = "moves"
    __table_args__ = (UniqueConstraint("date", name="uq_move_date"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    date: Mapped[date] = mapped_column(Date)
    goal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(default=False, server_default="false")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Obligation(Base):
    __tablename__ = "obligations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DailyVisit(Base):
    """Стрик заходов. Дата — в таймзоне пользователя (Europe/Berlin)."""
    __tablename__ = "daily_visits"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
```

В классе `Goal` добавить после `note`:

```python
    # Каскад (§4.5) и фильтр 4 вопросов (§4.4). У существующих финансовых
    # целей каскад пустой — это законное состояние, UI подсветит «нужен каскад».
    sphere: Mapped[str] = mapped_column(Text, default="", server_default="")
    year_vision: Mapped[str] = mapped_column(Text, default="", server_default="")
    quarter_milestone: Mapped[str] = mapped_column(Text, default="", server_default="")
    week_target: Mapped[str] = mapped_column(Text, default="", server_default="")
    metric_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("metrics.id", ondelete="SET NULL"), nullable=True)
    filter_has_score: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_long_horizon: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_matches_values: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_uses_top_talents: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_override_conscious: Mapped[bool] = mapped_column(default=False, server_default="false")
    last_progress_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    alt_paths: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
```

И сделать `target_minor` необязательным:

```python
    target_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
```

- [ ] **Step 5: Прогнать тест**

Run: `cd api && uv run pytest tests/test_models_efficiency.py -q`
Expected: PASS (4 passed)

- [ ] **Step 6: Сгенерировать миграцию и проверить отсутствие дрейфа**

```bash
cd api && uv run alembic revision --autogenerate -m "efficiency layer" --rev-id 0010
```

Открыть полученный файл, убедиться, что в нём: `create_table` для `metrics`, `moves`, `obligations`, `daily_visits`; `add_column` для 12 полей `goals`; `alter_column("goals", "target_minor", nullable=True)`. Переименовать файл в `0010_efficiency_layer.py`. Лишние операции (например, попытки пересоздать существующие индексы) удалить.

- [ ] **Step 7: Применить и убедиться, что дрейфа нет**

```bash
cd api && uv run alembic upgrade head && uv run pytest -q
```
Expected: `0010` применилась, вся сюита зелёная.

- [ ] **Step 8: Коммит**

```bash
git add SPEC.md api/app/models.py api/alembic/versions/0010_efficiency_layer.py api/tests/test_models_efficiency.py
git commit -m "feat(phase1): модели слоя эффективности и миграция 0010"
```

---

### Task 2: Чистые вычисления авто-метрик

**Files:**
- Create: `api/app/metrics_calc.py`
- Test: `api/tests/test_metrics_calc.py`

**Interfaces:**
- Produces:
  - `same_day_bounds(today: date) -> tuple[date, date, date, date]` — `(cur_start, cur_end, prev_start, prev_end)`, где `prev_end` — тот же день месяца, приклампленный к длине прошлого месяца
  - `savings_rate(income_minor: int, expense_minor: int) -> Decimal | None` — `None`, если дохода нет
  - `portfolio_return_pct(cost_minor: int, value_minor: int) -> Decimal | None` — `None` при нулевых вложениях
  - `is_green(my: Decimal | None, rival: Decimal | None, direction: str) -> bool`

- [ ] **Step 1: Написать падающий тест**

`api/tests/test_metrics_calc.py`:

```python
from datetime import date
from decimal import Decimal

import pytest

from app import metrics_calc as mc


def test_same_day_bounds_compares_like_for_like():
    """Главное свойство: неполный месяц сравнивается с таким же неполным."""
    cur_start, cur_end, prev_start, prev_end = mc.same_day_bounds(date(2026, 8, 16))
    assert (cur_start, cur_end) == (date(2026, 8, 1), date(2026, 8, 16))
    assert (prev_start, prev_end) == (date(2026, 7, 1), date(2026, 7, 16))


def test_same_day_bounds_clamps_to_short_month():
    """31 марта не с чем сравнивать в феврале — берём последний день февраля."""
    _, _, prev_start, prev_end = mc.same_day_bounds(date(2026, 3, 31))
    assert (prev_start, prev_end) == (date(2026, 2, 1), date(2026, 2, 28))


def test_same_day_bounds_january_looks_into_december():
    _, _, prev_start, prev_end = mc.same_day_bounds(date(2026, 1, 10))
    assert (prev_start, prev_end) == (date(2025, 12, 1), date(2025, 12, 10))


def test_savings_rate():
    assert mc.savings_rate(200000, 150000) == Decimal("25")


def test_savings_rate_without_income_is_none():
    """Месяц без доходов — «—» на экране, а не деление на ноль."""
    assert mc.savings_rate(0, 15000) is None


def test_savings_rate_can_go_negative():
    assert mc.savings_rate(100000, 150000) == Decimal("-50")


def test_portfolio_return():
    assert mc.portfolio_return_pct(100000, 112500) == Decimal("12.5")


def test_portfolio_return_without_cost_is_none():
    assert mc.portfolio_return_pct(0, 5000) is None


@pytest.mark.parametrize("my,rival,direction,expected", [
    (Decimal(22), Decimal(30), "higher_wins", False),
    (Decimal(30), Decimal(30), "higher_wins", True),     # равенство — не проигрыш
    (Decimal(31), Decimal(30), "higher_wins", True),
    (Decimal(900), Decimal(1000), "lower_wins", True),   # расходы: меньше = лучше
    (Decimal(1100), Decimal(1000), "lower_wins", False),
    (None, Decimal(30), "higher_wins", False),           # значения нет — не зелёная
    (Decimal(30), None, "higher_wins", False),
])
def test_is_green(my, rival, direction, expected):
    assert mc.is_green(my, rival, direction) is expected
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_metrics_calc.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.metrics_calc'`

- [ ] **Step 3: Реализовать `api/app/metrics_calc.py`**

```python
"""Чистые вычисления авто-метрик — без БД, чтобы их можно было проверять
таблично. Значения метрик — Decimal в единицах метрики (%, €), не минорные:
процент деньгами не является.
"""
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def same_day_bounds(today: date) -> tuple[date, date, date, date]:
    """Границы «этот месяц по сегодня» и «прошлый месяц по тот же день».

    День-к-дню, а не полный месяц против неполного (§4.3): 16 августа
    сравнивается с 1–16 июля, иначе счёт всегда в пользу прошлого месяца.
    """
    cur_start = today.replace(day=1)
    prev_year, prev_month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    prev_last = calendar.monthrange(prev_year, prev_month)[1]
    prev_start = date(prev_year, prev_month, 1)
    prev_end = date(prev_year, prev_month, min(today.day, prev_last))
    return cur_start, today, prev_start, prev_end


def _pct(part: int, whole: int) -> Decimal:
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def savings_rate(income_minor: int, expense_minor: int) -> Decimal | None:
    """(доходы − расходы) / доходы, %. Без доходов метрики нет — None."""
    if income_minor <= 0:
        return None
    return _pct(income_minor - expense_minor, income_minor)


def portfolio_return_pct(cost_minor: int, value_minor: int) -> Decimal | None:
    if cost_minor <= 0:
        return None
    return _pct(value_minor - cost_minor, cost_minor)


def is_green(my: Decimal | None, rival: Decimal | None, direction: str) -> bool:
    """Равенство считается выигрышем: догнал соперника — уже не отстаёшь."""
    if my is None or rival is None:
        return False
    return my >= rival if direction == "higher_wins" else my <= rival
```

- [ ] **Step 4: Прогнать тест**

Run: `cd api && uv run pytest tests/test_metrics_calc.py -q`
Expected: PASS (13 passed)

- [ ] **Step 5: Коммит**

```bash
git add api/app/metrics_calc.py api/tests/test_metrics_calc.py
git commit -m "feat(phase1): чистые вычисления авто-метрик"
```

---

### Task 3: Сервис метрик и ручка `/metrics`

**Files:**
- Create: `api/app/metrics_service.py`, `api/app/routers/metrics.py`
- Modify: `api/app/main.py`, `api/app/schemas.py`, `api/app/seed.py`
- Test: `api/tests/test_metrics_api.py`

**Interfaces:**
- Consumes: `metrics_calc.same_day_bounds`, `metrics_calc.savings_rate`, `metrics_calc.portfolio_return_pct`, `metrics_calc.is_green`; `stats.spent_expr()` из `api/app/stats.py`.
- Produces: `GET /metrics` → `[{id, title, unit, source, auto_kind, my_value, rival_label, rival_value, direction, is_green, hint}]`, где `my_value`/`rival_value` — строки-десятичные или `null`, `hint` — дополнительная строка карточки (для `debt_burndown` — ближайший дедлайн, иначе `""`). `PATCH /metrics/{id}` принимает `{my_value, rival_value, rival_label, title}`.

- [ ] **Step 1: Написать падающий тест**

`api/tests/test_metrics_api.py`:

```python
from datetime import datetime, timezone

from app import metrics_service
from app.models import Account, Debt, Investment, Metric, Transaction


async def _acc(session) -> Account:
    a = Account(name="C24", currency="EUR", kind="bank")
    session.add(a)
    await session.commit()
    return a


async def _tx(session, acc, amount, day, kind="regular") -> None:
    session.add(Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=datetime.fromisoformat(f"{day}T12:00:00+00:00"),
        merchant="x", source="manual", kind=kind))
    await session.commit()


def _freeze(monkeypatch, iso: str) -> None:
    monkeypatch.setattr(metrics_service, "_today",
                        lambda: datetime.fromisoformat(iso).date())


async def test_expenses_vs_prev_month_is_day_to_day(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    acc = await _acc(session)
    await _tx(session, acc, -10000, "2026-08-05")
    await _tx(session, acc, -50000, "2026-07-03")
    await _tx(session, acc, -90000, "2026-07-25")     # позже 16-го — в счёт не идёт
    session.add(Metric(title="Расходы", unit="€", source="finance_auto",
                       auto_kind="expenses_vs_prev_month", rival_kind="prev_period",
                       rival_label="июль", direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "100.00" and m["rival_value"] == "500.00"
    assert m["is_green"] is True                       # тратим меньше — выигрываем


async def test_savings_rate_without_income_shows_nothing(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    acc = await _acc(session)
    await _tx(session, acc, -10000, "2026-08-05")
    session.add(Metric(title="Норма сбережений", unit="%", source="finance_auto",
                       auto_kind="savings_rate", rival_kind="target",
                       rival_label="таргет 20%", rival_value=20,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] is None and m["is_green"] is False


async def test_savings_rate_counts_income_and_expenses(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    acc = await _acc(session)
    await _tx(session, acc, 200000, "2026-08-01")
    await _tx(session, acc, -150000, "2026-08-05")
    await _tx(session, acc, -99999, "2026-08-06", kind="transfer")   # перевод не расход
    session.add(Metric(title="Норма сбережений", unit="%", source="finance_auto",
                       auto_kind="savings_rate", rival_kind="target", rival_value=20,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "25.00" and m["is_green"] is True


async def test_debt_burndown_reports_nearest_deadline(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    session.add(Debt(direction="lent", counterparty="Рома", amount_minor=15000,
                     currency="EUR", issued_at=datetime(2026, 8, 1).date(),
                     due_date=datetime(2026, 8, 30).date(), status="open"))
    session.add(Metric(title="Долги", unit="€", source="finance_auto",
                       auto_kind="debt_burndown", rival_kind="target",
                       rival_label="ноль", rival_value=0,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "150.00" and m["is_green"] is False
    assert "2026-08-30" in m["hint"]


async def test_invest_vs_benchmark(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    session.add(Investment(kind="stock", name="VWCE", currency="EUR",
                           cost_minor=100000, value_minor=112500))
    session.add(Metric(title="Портфель", unit="%", source="finance_auto",
                       auto_kind="invest_vs_benchmark", rival_kind="benchmark",
                       rival_label="бенчмарк 8%", rival_value=8,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "12.50" and m["is_green"] is True


async def test_manual_metric_is_returned_as_is(client, session) -> None:
    session.add(Metric(title="Вес", unit="кг", source="manual", my_value=82,
                       rival_kind="target", rival_label="таргет 78", rival_value=78,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "82.0000"      # Numeric(18,4) отдаётся строкой как есть
    assert m["is_green"] is False


async def test_patch_manual_metric(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual", my_value=82,
                            rival_kind="target", rival_value=78,
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "77.5"})
    assert r.status_code == 200 and r.json()["is_green"] is True


async def test_metrics_sorted_and_inactive_hidden(client, session) -> None:
    session.add(Metric(title="Вторая", source="manual", sort_order=2, direction="higher_wins"))
    session.add(Metric(title="Первая", source="manual", sort_order=1, direction="higher_wins"))
    session.add(Metric(title="Скрытая", source="manual", sort_order=0,
                       direction="higher_wins", is_active=False))
    await session.commit()

    titles = [m["title"] for m in (await client.get("/metrics")).json()]
    assert titles == ["Первая", "Вторая"]
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_metrics_api.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.metrics_service'`

- [ ] **Step 3: Реализовать `api/app/metrics_service.py`**

```python
"""Значения авто-метрик из существующих финансовых данных."""
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import debts_service, metrics_calc, stats
from app.models import Debt, Investment, Metric, Transaction


def _today() -> date:      # вынесено для подмены в тестах
    return datetime.now(timezone.utc).date()


def _utc(d: date, end: bool = False) -> datetime:
    return datetime.combine(d, time.max if end else time.min, timezone.utc)


async def _spend_minor(s: AsyncSession, since: date, until: date) -> int:
    """Положительная сумма трат за период (в БД траты отрицательные)."""
    total = await s.scalar(select(func.coalesce(func.sum(stats.spent_expr()), 0)).where(
        Transaction.occurred_at >= _utc(since), Transaction.occurred_at <= _utc(until, end=True)))
    return -int(total or 0)


async def _income_minor(s: AsyncSession, since: date, until: date) -> int:
    total = await s.scalar(select(func.coalesce(func.sum(Transaction.amount_base_minor), 0)).where(
        Transaction.amount_base_minor > 0, Transaction.kind == "regular",
        Transaction.occurred_at >= _utc(since), Transaction.occurred_at <= _utc(until, end=True)))
    return int(total or 0)


async def _debt_state(s: AsyncSession) -> tuple[int, str]:
    """Остаток по открытым долгам и подпись с ближайшим дедлайном."""
    debts = list(await s.scalars(select(Debt).where(Debt.status == "open")))
    remaining = 0
    nearest: Debt | None = None
    for d in debts:
        remaining += max(d.amount_minor - await debts_service.repaid(s, d), 0)
        if d.due_date and (nearest is None or d.due_date < nearest.due_date):
            nearest = d
    if nearest is None:
        return remaining, ""
    overdue = nearest.due_date < _today()
    prefix = "просрочен" if overdue else "ближайший"
    return remaining, f"{prefix}: {nearest.counterparty} · {nearest.due_date.isoformat()}"


async def _auto_value(s: AsyncSession, kind: str) -> tuple[Decimal | None, Decimal | None, str]:
    """(моё значение, значение соперника или None если из настройки, подсказка)."""
    today = _today()
    cur_start, cur_end, prev_start, prev_end = metrics_calc.same_day_bounds(today)

    if kind == "expenses_vs_prev_month":
        my = Decimal(await _spend_minor(s, cur_start, cur_end)) / 100
        rival = Decimal(await _spend_minor(s, prev_start, prev_end)) / 100
        return my.quantize(Decimal("0.01")), rival.quantize(Decimal("0.01")), ""

    if kind == "savings_rate":
        income = await _income_minor(s, cur_start, cur_end)
        expense = await _spend_minor(s, cur_start, cur_end)
        return metrics_calc.savings_rate(income, expense), None, ""

    if kind == "debt_burndown":
        remaining, hint = await _debt_state(s)
        return (Decimal(remaining) / 100).quantize(Decimal("0.01")), None, hint

    if kind == "invest_vs_benchmark":
        cost, value = (await s.execute(select(
            func.coalesce(func.sum(Investment.cost_minor), 0),
            func.coalesce(func.sum(Investment.value_minor), 0),
        ).where(Investment.is_active))).one()
        return metrics_calc.portfolio_return_pct(int(cost), int(value)), None, ""

    return None, None, ""


async def board(s: AsyncSession) -> list[dict]:
    metrics = list(await s.scalars(
        select(Metric).where(Metric.is_active).order_by(Metric.sort_order, Metric.title)))
    out = []
    for m in metrics:
        my, rival, hint = (await _auto_value(s, m.auto_kind or "")
                           if m.source == "finance_auto" else (m.my_value, None, ""))
        # Соперник из настройки метрики важнее вычисленного: таргет задаёт
        # пользователь, а prev_period взять неоткуда, кроме расчёта.
        rival_value = rival if m.rival_kind == "prev_period" else m.rival_value
        out.append({
            "id": str(m.id), "title": m.title, "unit": m.unit, "source": m.source,
            "auto_kind": m.auto_kind,
            "my_value": str(my) if my is not None else None,
            "rival_kind": m.rival_kind, "rival_label": m.rival_label,
            "rival_value": str(rival_value) if rival_value is not None else None,
            "direction": m.direction,
            "is_green": metrics_calc.is_green(my, rival_value, m.direction),
            "hint": hint,
        })
    return out
```

- [ ] **Step 4: Реализовать `api/app/routers/metrics.py`**

```python
import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import metrics_service as svc
from app.db import get_session
from app.models import Metric
from app.schemas import MetricPatch

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("")
async def list_metrics(s: AsyncSession = Depends(get_session)) -> list[dict]:
    return await svc.board(s)


@router.patch("/{metric_id}")
async def patch_metric(metric_id: uuid.UUID, body: MetricPatch,
                       s: AsyncSession = Depends(get_session)) -> dict:
    m = await s.get(Metric, metric_id)
    if not m:
        raise HTTPException(404, "метрика не найдена")
    data = body.model_dump(exclude_unset=True)
    if m.source == "finance_auto" and "my_value" in data:
        raise HTTPException(400, "значение авто-метрики считается из операций")
    for key in ("title", "rival_label"):
        if key in data and data[key] is not None:
            setattr(m, key, data[key])
    for key in ("my_value", "rival_value"):
        if key in data:
            try:
                setattr(m, key, Decimal(data[key]) if data[key] is not None else None)
            except InvalidOperation as e:
                raise HTTPException(422, f"не число: {data[key]!r}") from e
    await s.commit()
    board = await svc.board(s)
    return next(x for x in board if x["id"] == str(metric_id))
```

В `api/app/schemas.py`:

```python
class MetricPatch(BaseModel):
    title: str | None = None
    my_value: str | None = None
    rival_label: str | None = None
    rival_value: str | None = None
```

В `api/app/main.py` — добавить `metrics` в импорт роутеров и строку
`app.include_router(metrics.router, dependencies=[Depends(require_user)])`.

- [ ] **Step 5: Засеять стартовые метрики в `api/app/seed.py`**

Добавить в конец функции сида (рядом с категориями), идемпотентно по `title`:

```python
METRICS = [
    ("Расходы месяца", "€", "expenses_vs_prev_month", "prev_period",
     "прошлый месяц", None, "lower_wins", 1),
    ("Норма сбережений", "%", "savings_rate", "target", "таргет 20%", 20, "higher_wins", 2),
    ("Долги", "€", "debt_burndown", "target", "ноль", 0, "lower_wins", 3),
    ("Портфель", "%", "invest_vs_benchmark", "benchmark", "бенчмарк 8%", 8, "higher_wins", 4),
]

for title, unit, auto_kind, rival_kind, rival_label, rival_value, direction, order in METRICS:
    existing = await s.scalar(select(Metric).where(Metric.title == title))
    if existing:
        continue
    s.add(Metric(title=title, unit=unit, source="finance_auto", auto_kind=auto_kind,
                 rival_kind=rival_kind, rival_label=rival_label,
                 rival_value=rival_value, direction=direction, sort_order=order))
await s.commit()
```

- [ ] **Step 6: Прогнать тесты**

Run: `cd api && uv run pytest tests/test_metrics_api.py tests/test_seed.py -q`
Expected: PASS

- [ ] **Step 7: Коммит**

```bash
git add api/app/metrics_service.py api/app/routers/metrics.py api/app/schemas.py api/app/main.py api/app/seed.py api/tests/test_metrics_api.py
git commit -m "feat(phase1): авто-метрики и ручка /metrics"
```

---

### Task 4: Стрик заходов

**Files:**
- Create: `api/app/daytime.py`, `api/app/streak.py`, `api/app/routers/visits.py`
- Modify: `api/app/main.py`
- Test: `api/tests/test_streak.py`, `api/tests/test_visits_api.py`

**Interfaces:**
- Produces: `daytime.USER_TZ = ZoneInfo("Europe/Berlin")`, `daytime.now() -> datetime`, `daytime.today() -> date` — единственное место, где определяется «сегодня» пользователя; Task 5 и Task 6 берут его отсюда. `streak.current(dates: list[date], today: date) -> int`, `streak.record(dates: list[date]) -> int`; `POST /visits/today` → `{"date": "YYYY-MM-DD", "streak_days": N, "record_days": R}`.

- [ ] **Step 1: Написать падающий тест чистой логики**

`api/tests/test_streak.py`:

```python
from datetime import date

from app import streak

D = date


def test_streak_counts_back_from_today():
    dates = [D(2026, 8, 14), D(2026, 8, 15), D(2026, 8, 16)]
    assert streak.current(dates, D(2026, 8, 16)) == 3


def test_streak_survives_until_yesterday():
    """Сегодня ещё не заходил — вчерашняя серия жива, а не обнулена."""
    dates = [D(2026, 8, 14), D(2026, 8, 15)]
    assert streak.current(dates, D(2026, 8, 16)) == 2


def test_streak_breaks_after_skipped_day():
    dates = [D(2026, 8, 10), D(2026, 8, 11), D(2026, 8, 14)]
    assert streak.current(dates, D(2026, 8, 16)) == 0


def test_streak_ignores_gaps_before_the_tail():
    dates = [D(2026, 8, 1), D(2026, 8, 2), D(2026, 8, 15), D(2026, 8, 16)]
    assert streak.current(dates, D(2026, 8, 16)) == 2


def test_streak_empty():
    assert streak.current([], D(2026, 8, 16)) == 0


def test_record_is_longest_run_ever():
    dates = [D(2026, 8, 1), D(2026, 8, 2), D(2026, 8, 3),
             D(2026, 8, 10), D(2026, 8, 11)]
    assert streak.record(dates) == 3


def test_record_handles_month_boundary():
    dates = [D(2026, 7, 30), D(2026, 7, 31), D(2026, 8, 1)]
    assert streak.record(dates) == 3


def test_record_empty():
    assert streak.record([]) == 0
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_streak.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.streak'`

- [ ] **Step 3: Реализовать `api/app/streak.py`**

```python
"""Стрик заходов: длина текущей серии и рекорд.

Серия не обнуляется, пока сегодня ещё не наступил разрыв: если последний
заход был вчера, серия жива — иначе стрик умирал бы каждое утро до открытия.
"""
from datetime import date, timedelta


def current(dates: list[date], today: date) -> int:
    known = set(dates)
    cursor = today if today in known else today - timedelta(days=1)
    if cursor not in known:
        return 0
    length = 0
    while cursor in known:
        length += 1
        cursor -= timedelta(days=1)
    return length


def record(dates: list[date]) -> int:
    known = sorted(set(dates))
    best = run = 0
    prev: date | None = None
    for d in known:
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best
```

- [ ] **Step 4: Прогнать тест**

Run: `cd api && uv run pytest tests/test_streak.py -q`
Expected: PASS (8 passed)

- [ ] **Step 5: Создать `api/app/daytime.py`**

Единственное место, где определяется «сегодня» пользователя, — им же пользуются ходы дня (Task 5) и обязательства (Task 6):

```python
"""«Сегодня» пользователя. День считается в Europe/Berlin, а не в UTC:
заход в 00:30 по Берлину — сегодняшний, а не вчерашний."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

USER_TZ = ZoneInfo("Europe/Berlin")


def now() -> datetime:      # вынесено для подмены в тестах
    return datetime.now(timezone.utc)


def today() -> date:
    return now().astimezone(USER_TZ).date()
```

- [ ] **Step 6: Написать падающий тест ручки**

`api/tests/test_visits_api.py`:

```python
from datetime import date

from sqlalchemy import select

from app import daytime
from app.models import DailyVisit


def _freeze(monkeypatch, d: date) -> None:
    monkeypatch.setattr(daytime, "today", lambda: d)


async def test_first_visit_starts_streak(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    r = await client.post("/visits/today")
    assert r.status_code == 200
    assert r.json() == {"date": "2026-08-16", "streak_days": 1, "record_days": 1}


async def test_repeat_visit_same_day_is_idempotent(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 16))
    await client.post("/visits/today")
    r = await client.post("/visits/today")
    assert r.json()["streak_days"] == 1
    assert len(list(await session.scalars(select(DailyVisit)))) == 1


async def test_streak_grows_next_day(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, date(2026, 8, 15))
    await client.post("/visits/today")
    _freeze(monkeypatch, date(2026, 8, 16))
    assert (await client.post("/visits/today")).json()["streak_days"] == 2


async def test_record_survives_broken_streak(client, session, monkeypatch) -> None:
    for d in (date(2026, 8, 1), date(2026, 8, 2), date(2026, 8, 3)):
        _freeze(monkeypatch, d)
        await client.post("/visits/today")
    _freeze(monkeypatch, date(2026, 8, 16))
    body = (await client.post("/visits/today")).json()
    assert body == {"date": "2026-08-16", "streak_days": 1, "record_days": 3}


async def test_day_is_counted_in_user_timezone(client, session, monkeypatch) -> None:
    """23:30 UTC 15 августа — это уже 16-е в Берлине, день должен смениться."""
    from datetime import datetime, timezone
    monkeypatch.setattr(daytime, "now",
                        lambda: datetime(2026, 8, 15, 23, 30, tzinfo=timezone.utc))
    r = await client.post("/visits/today")
    assert r.json()["date"] == "2026-08-16"
```

- [ ] **Step 7: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_visits_api.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.routers.visits'`

- [ ] **Step 8: Реализовать `api/app/routers/visits.py`**

```python
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime, streak
from app.db import get_session
from app.models import DailyVisit

router = APIRouter(prefix="/visits", tags=["visits"])


@router.post("/today")
async def visit_today(s: AsyncSession = Depends(get_session)) -> dict:
    today = daytime.today()
    # ON CONFLICT DO NOTHING: Пульт дёргает ручку при каждом открытии,
    # второй заход за день не должен падать на первичном ключе.
    await s.execute(insert(DailyVisit).values(date=today).on_conflict_do_nothing())
    await s.commit()
    dates = list(await s.scalars(select(DailyVisit.date)))
    return {"date": today.isoformat(),
            "streak_days": streak.current(dates, today),
            "record_days": streak.record(dates)}
```

В `api/app/main.py` — импорт `visits` и `app.include_router(visits.router, dependencies=[Depends(require_user)])`.

- [ ] **Step 9: Прогнать тесты**

Run: `cd api && uv run pytest tests/test_streak.py tests/test_visits_api.py -q`
Expected: PASS (13 passed)

- [ ] **Step 10: Коммит**

```bash
git add api/app/daytime.py api/app/streak.py api/app/routers/visits.py api/app/main.py api/tests/test_streak.py api/tests/test_visits_api.py
git commit -m "feat(phase1): стрик заходов в таймзоне пользователя"
```

---

### Task 5: Ход дня

**Files:**
- Create: `api/app/routers/moves.py`
- Modify: `api/app/main.py`, `api/app/schemas.py`
- Test: `api/tests/test_moves_api.py`

**Interfaces:**
- Consumes: `daytime.today()` и `daytime.now()` из Task 4 — ход дня живёт в той же таймзоне, что и стрик.
- Produces: `GET /moves/today` → `MoveOut | null`; `POST /moves` `{goal_id, title}` → `MoveOut` (409, если ход на сегодня уже есть); `POST /moves/{id}/done` → `MoveOut`; `DELETE /moves/{id}`. `MoveOut = {id, date, goal_id, goal_title, goal_week_target, goal_year_vision, title, done, done_at}` — цепочка §4.2 отдаётся вместе с ходом, чтобы Пульт не делал второй запрос.

- [ ] **Step 1: Написать падающий тест**

`api/tests/test_moves_api.py`:

```python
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
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_moves_api.py -q`
Expected: FAIL — 404 на `/moves/today`

- [ ] **Step 3: Реализовать `api/app/routers/moves.py`**

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.db import get_session
from app.models import Goal, Move
from app.schemas import MoveIn

router = APIRouter(prefix="/moves", tags=["moves"])


def _out(m: Move, g: Goal) -> dict:
    return {"id": str(m.id), "date": m.date.isoformat(), "goal_id": str(g.id),
            "goal_title": g.title, "goal_week_target": g.week_target,
            "goal_year_vision": g.year_vision, "title": m.title, "done": m.done,
            "done_at": m.done_at.isoformat() if m.done_at else None}


async def _with_goal(s: AsyncSession, m: Move) -> dict:
    return _out(m, await s.get(Goal, m.goal_id))


@router.get("/today")
async def move_today(s: AsyncSession = Depends(get_session)) -> dict | None:
    m = await s.scalar(select(Move).where(Move.date == daytime.today()))
    return await _with_goal(s, m) if m else None


@router.post("", status_code=201)
async def create_move(body: MoveIn, s: AsyncSession = Depends(get_session)) -> dict:
    g = await s.get(Goal, body.goal_id)
    if not g:
        raise HTTPException(404, "цель не найдена")
    today = daytime.today()
    if await s.scalar(select(Move).where(Move.date == today)):
        raise HTTPException(409, "ход дня уже выбран")
    m = Move(date=today, goal_id=g.id, title=body.title.strip())
    s.add(m)
    await s.commit()
    return _out(m, g)


@router.post("/{move_id}/done")
async def finish_move(move_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    m = await s.get(Move, move_id)
    if not m:
        raise HTTPException(404, "ход не найден")
    m.done, m.done_at = True, daytime.now()
    g = await s.get(Goal, m.goal_id)
    # Ход по цели — это и есть движение: сбрасывает флаг «без движения 3 недели».
    g.last_progress_at = m.done_at
    await s.commit()
    return _out(m, g)


@router.delete("/{move_id}", status_code=204)
async def delete_move(move_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    m = await s.get(Move, move_id)
    if not m:
        raise HTTPException(404, "ход не найден")
    await s.delete(m)
    await s.commit()
```

В `api/app/schemas.py`:

```python
class MoveIn(BaseModel):
    goal_id: uuid.UUID
    title: str = Field(min_length=1)
```

В `api/app/main.py` — импорт `moves` и регистрация роутера.

- [ ] **Step 4: Прогнать тесты**

Run: `cd api && uv run pytest tests/test_moves_api.py tests/test_visits_api.py -q`
Expected: PASS

- [ ] **Step 5: Коммит**

```bash
git add api/app/routers/moves.py api/app/schemas.py api/app/main.py api/tests/
git commit -m "feat(phase1): ход дня с цепочкой до цели года"
```

---

### Task 6: Обязательства с лимитом 5

**Files:**
- Create: `api/app/routers/obligations.py`
- Modify: `api/app/main.py`, `api/app/schemas.py`
- Test: `api/tests/test_obligations_api.py`

**Interfaces:**
- Produces: `GET /obligations` → `{active: [...], released: [...], count: N, limit: 5, over_limit: bool}`; `POST /obligations` `{title, force?: bool}` → 201 либо **409** с телом `{"detail": {"message": "перегруз — что снимешь?", "active": [{id,title}], "limit": 5}}`; `POST /obligations/{id}/release`; `POST /obligations/{id}/restore`.

- [ ] **Step 1: Написать падающий тест**

`api/tests/test_obligations_api.py`:

```python
from sqlalchemy import func, select

from app.models import Obligation

LIMIT = 5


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
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_obligations_api.py -q`
Expected: FAIL — 404 на `/obligations`

- [ ] **Step 3: Реализовать `api/app/routers/obligations.py`**

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import daytime
from app.db import get_session
from app.models import Obligation
from app.schemas import ObligationIn

router = APIRouter(prefix="/obligations", tags=["obligations"])

LIMIT = 5


def _out(o: Obligation) -> dict:
    return {"id": str(o.id), "title": o.title, "taken_at": o.taken_at.isoformat(),
            "released_at": o.released_at.isoformat() if o.released_at else None}


async def _active(s: AsyncSession) -> list[Obligation]:
    # with_for_update: проверка лимита и вставка должны быть одной операцией,
    # иначе два параллельных «беру» проскочат мимо инварианта.
    return list(await s.scalars(
        select(Obligation).where(Obligation.released_at.is_(None))
        .order_by(Obligation.taken_at).with_for_update()))


async def _guard_limit(s: AsyncSession, force: bool) -> None:
    active = await _active(s)
    if len(active) < LIMIT or force:
        return
    raise HTTPException(409, {"message": "перегруз — что снимешь?",
                              "active": [{"id": str(o.id), "title": o.title} for o in active],
                              "limit": LIMIT})


@router.get("")
async def list_obligations(s: AsyncSession = Depends(get_session)) -> dict:
    rows = list(await s.scalars(select(Obligation).order_by(Obligation.taken_at)))
    active = [o for o in rows if o.released_at is None]
    return {"active": [_out(o) for o in active],
            "released": [_out(o) for o in rows if o.released_at is not None],
            "count": len(active), "limit": LIMIT, "over_limit": len(active) > LIMIT}


@router.post("", status_code=201)
async def take(body: ObligationIn, s: AsyncSession = Depends(get_session)) -> dict:
    await _guard_limit(s, body.force)
    o = Obligation(title=body.title.strip(), taken_at=daytime.now())
    s.add(o)
    await s.commit()
    return _out(o)


@router.post("/{obligation_id}/release")
async def release(obligation_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> dict:
    o = await s.get(Obligation, obligation_id)
    if not o:
        raise HTTPException(404, "обязательство не найдено")
    o.released_at = daytime.now()
    await s.commit()
    return _out(o)


@router.post("/{obligation_id}/restore")
async def restore(obligation_id: uuid.UUID, force: bool = False,
                  s: AsyncSession = Depends(get_session)) -> dict:
    o = await s.get(Obligation, obligation_id)
    if not o:
        raise HTTPException(404, "обязательство не найдено")
    await _guard_limit(s, force)
    o.released_at = None
    await s.commit()
    return _out(o)
```

В `api/app/schemas.py`:

```python
class ObligationIn(BaseModel):
    title: str = Field(min_length=1)
    force: bool = False
```

В `api/app/main.py` — импорт `obligations` и регистрация роутера.

- [ ] **Step 4: Прогнать тесты**

Run: `cd api && uv run pytest tests/test_obligations_api.py -q`
Expected: PASS (7 passed)

- [ ] **Step 5: Коммит**

```bash
git add api/app/routers/obligations.py api/app/schemas.py api/app/main.py api/tests/test_obligations_api.py
git commit -m "feat(phase1): обязательства с лимитом 5 на уровне данных"
```

---

### Task 7: Каскад и фильтр 4 вопросов в целях

**Files:**
- Modify: `api/app/routers/goals.py`, `api/app/schemas.py`, `api/app/goals_calc.py`, `web/src/api/client.ts`, `web/src/pages/Goals.tsx`, `web/src/pages/Pult.tsx`
- Test: `api/tests/test_goals_filter.py`, `api/tests/test_goals.py` (правка существующих ожиданий)

**Interfaces:**
- Consumes: поля `Goal` из Task 1.
- Produces: `POST /goals` принимает `{title, sphere, year_vision, quarter_milestone, week_target, alt_paths, metric_id, filter: {has_score, long_horizon, matches_values, uses_top_talents, override_conscious}}` плюс прежние финансовые поля (все опциональны). При проваленном фильтре без `override_conscious` — **400** с телом `{"message": "...", "failed": ["has_score", ...]}`. `GoalOut` дополняется `sphere`, `year_vision`, `quarter_milestone`, `week_target`, `alt_paths`, `out_of_filter: bool`, `stale: bool` (нет движения > 21 дня), `pct: int | None`, `remaining_minor: int | None`.

- [ ] **Step 1: Написать падающий тест**

`api/tests/test_goals_filter.py`:

```python
FULL = {"has_score": True, "long_horizon": True,
        "matches_values": True, "uses_top_talents": True}


def _goal(**over) -> dict:
    return {"title": "Подушка", "sphere": "Финансы",
            "year_vision": "полгода расходов на счету",
            "quarter_milestone": "3 000 € к декабрю", "week_target": "отложить 300 €",
            "filter": FULL} | over


async def test_goal_without_money_target_is_valid(client, session) -> None:
    """Цель «Тело» деньгами не меряется — target_minor не обязателен."""
    r = await client.post("/goals", json=_goal(title="Бег", sphere="Тело",
                                               year_vision="полумарафон"))
    assert r.status_code == 201
    assert r.json()["pct"] is None and r.json()["target_minor"] is None


async def test_year_vision_is_required(client, session) -> None:
    r = await client.post("/goals", json=_goal(year_vision=""))
    assert r.status_code == 422


async def test_failed_filter_is_rejected_with_reasons(client, session) -> None:
    r = await client.post("/goals", json=_goal(
        filter=FULL | {"has_score": False, "matches_values": False}))
    assert r.status_code == 400
    assert set(r.json()["detail"]["failed"]) == {"has_score", "matches_values"}


async def test_conscious_override_saves_and_marks(client, session) -> None:
    r = await client.post("/goals", json=_goal(
        filter=FULL | {"has_score": False, "override_conscious": True}))
    assert r.status_code == 201
    assert r.json()["out_of_filter"] is True


async def test_clean_goal_is_not_out_of_filter(client, session) -> None:
    assert (await client.post("/goals", json=_goal())).json()["out_of_filter"] is False


async def test_alt_paths_round_trip(client, session) -> None:
    r = await client.post("/goals", json=_goal(alt_paths=["копить", "подработка"]))
    assert r.json()["alt_paths"] == ["копить", "подработка"]


async def test_stale_flag_after_three_weeks(client, session, monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone

    from app.models import Goal
    from sqlalchemy import select

    await client.post("/goals", json=_goal())
    g = (await session.scalars(select(Goal))).one()
    g.last_progress_at = datetime.now(timezone.utc) - timedelta(days=22)
    await session.commit()

    assert (await client.get("/goals")).json()[0]["stale"] is True


async def test_fresh_goal_is_not_stale(client, session) -> None:
    await client.post("/goals", json=_goal())
    assert (await client.get("/goals")).json()[0]["stale"] is False


async def test_financial_goal_still_reports_progress(client, session) -> None:
    r = await client.post("/goals", json=_goal(target_minor=300000))
    assert r.status_code == 201 and r.json()["pct"] == 0
    assert r.json()["remaining_minor"] == 300000
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd api && uv run pytest tests/test_goals_filter.py -q`
Expected: FAIL — 422 «field required: target_minor»

- [ ] **Step 3: Обновить схемы в `api/app/schemas.py`**

```python
class GoalFilterIn(BaseModel):
    has_score: bool = True
    long_horizon: bool = True
    matches_values: bool = True
    uses_top_talents: bool = True
    override_conscious: bool = False

    def failed(self) -> list[str]:
        return [name for name in
                ("has_score", "long_horizon", "matches_values", "uses_top_talents")
                if not getattr(self, name)]
```

`GoalIn` привести к виду:

```python
class GoalIn(BaseModel):
    title: str = Field(min_length=1)
    sphere: str = ""
    year_vision: str = Field(min_length=1)
    quarter_milestone: str = ""
    week_target: str = ""
    alt_paths: list[str] = Field(default_factory=list)
    metric_id: uuid.UUID | None = None
    filter: GoalFilterIn = Field(default_factory=GoalFilterIn)
    # Финансовая часть — только для целей-накоплений.
    target_minor: int | None = Field(default=None, gt=0)
    currency: str = "EUR"
    due_date: date | None = None
    pocket_id: uuid.UUID | None = None
    saved_minor: int = 0
    note: str = ""
```

`GoalPatch` дополнить теми же необязательными полями каскада и `filter`.
`GoalOut`: `target_minor: int | None`, `pct: int | None`, `remaining_minor: int | None`, плюс `sphere`, `year_vision`, `quarter_milestone`, `week_target`, `alt_paths: list[str]`, `out_of_filter: bool`, `stale: bool`.

- [ ] **Step 4: Обновить `api/app/goals_calc.py`**

```python
def progress(target_minor: int | None, saved_minor: int) -> int | None:
    """Без денежного таргета прогресса в процентах не существует."""
    if not target_minor:
        return None
    return max(0, min(100, round(saved_minor * 100 / target_minor)))


def remaining(target_minor: int | None, saved_minor: int) -> int | None:
    if target_minor is None:
        return None
    return max(0, target_minor - saved_minor)
```

- [ ] **Step 5: Обновить `api/app/routers/goals.py`**

В `create_goal` перед сохранением:

```python
    failed = body.filter.failed()
    if failed and not body.filter.override_conscious:
        raise HTTPException(400, {
            "message": "Эта цель провалила фильтр: "
                       + ", ".join(_FILTER_LABELS[f] for f in failed)
                       + ". Скорее всего, это чужая игра.",
            "failed": failed})
```

рядом с роутером:

```python
STALE_DAYS = 21
_FILTER_LABELS = {
    "has_score": "здесь нельзя вести счёт",
    "long_horizon": "это разовый тренд, а не 1–3 года",
    "matches_values": "это против твоих ценностей",
    "uses_top_talents": "здесь нужны твои слабые стороны",
}
```

В `_out` добавить:

```python
    "sphere": g.sphere, "year_vision": g.year_vision,
    "quarter_milestone": g.quarter_milestone, "week_target": g.week_target,
    "alt_paths": list(g.alt_paths or []),
    "out_of_filter": g.filter_override_conscious,
    "stale": bool(g.last_progress_at
                  and (today - g.last_progress_at.date()).days > STALE_DAYS),
```

При создании — `last_progress_at = daytime.now()`, поля фильтра пишутся из `body.filter`.

- [ ] **Step 6: Прогнать тесты**

Run: `cd api && uv run pytest tests/test_goals_filter.py tests/test_goals.py tests/test_goals_calc.py -q`
Expected: PASS. Существующие тесты целей, ожидающие обязательный `target_minor`, поправить на новый контракт — но **не ослаблять** проверки прогресса.

- [ ] **Step 7: Поправить фронт под новый контракт, чтобы ветка не осталась сломанной**

Полноценный UI целей делает Task 11, но контракт меняется здесь — значит здесь же фронт должен перестать врать. В `web/src/api/client.ts` тип `GoalT`:

```ts
export type GoalT = {
  id: string; title: string; target_minor: number | null; currency: string;
  due_date: string | null; pocket_id: string | null; pocket_name: string | null;
  saved_minor: number; status: string; note: string;
  pct: number | null; remaining_minor: number | null; days_left: number | null;
  sphere: string; year_vision: string; quarter_milestone: string; week_target: string;
  alt_paths: string[]; out_of_filter: boolean; stale: boolean;
};
```

В `web/src/pages/Goals.tsx` и `web/src/pages/Pult.tsx` прогресс-бар и подпись с процентами рендерить только при `g.pct !== null`; у цели без денежного таргета вместо полосы показывать `g.week_target || g.year_vision`.

Run: `cd web && npx tsc --noEmit && npx vitest run && npm run build`
Expected: всё зелёное.

- [ ] **Step 8: Коммит**

```bash
git add api/app/routers/goals.py api/app/schemas.py api/app/goals_calc.py api/tests/ web/src/api/client.ts web/src/pages/Goals.tsx web/src/pages/Pult.tsx
git commit -m "feat(phase1): каскад целей и фильтр 4 вопросов"
```

---

### Task 8: Навигация — /finance и ≤8 пунктов

**Files:**
- Create: `web/src/pages/Finance.tsx`
- Modify: `web/src/lib/nav.ts`, `web/src/lib/nav.test.ts`, `web/src/App.tsx`, `web/src/components/Layout.tsx`
- Test: `web/src/lib/nav.test.ts`

**Interfaces:**
- Produces: `PRIMARY_TABS` = Пульт `/`, Финансы `/finance`, Цели `/goals`, Настройки `/settings`; `MORE_ITEMS: NavItem[] = []`; `FINANCE_TABS: NavItem[]` = Обзор `/finance/overview`, Операции `/finance/transactions`, Счета `/finance/accounts`, По категориям `/finance/categories`, Инвестиции `/finance/investments`, Долги `/finance/debts`, Импорт C24 `/finance/import`; `LEGACY_REDIRECTS: Record<string, string>` — старый путь → новый.

- [ ] **Step 1: Обновить тест навигации**

`web/src/lib/nav.test.ts` — заменить блоки про MORE_ITEMS:

```ts
  it("главная навигация — 4 пункта, финансы одним разделом", () => {
    expect(PRIMARY_TABS.map(t => t.to)).toEqual(["/", "/finance", "/goals", "/settings"]);
  });

  it("критерий §4.7: пунктов навигации не больше восьми", () => {
    expect(PRIMARY_TABS.length + MORE_ITEMS.length).toBeLessThanOrEqual(8);
  });

  it("финансовое подменю накрывает все прежние финансовые экраны", () => {
    expect(FINANCE_TABS.map(t => t.to)).toEqual([
      "/finance/overview", "/finance/transactions", "/finance/accounts",
      "/finance/categories", "/finance/investments", "/finance/debts", "/finance/import",
    ]);
  });

  it("старые адреса ведут на новые — закладки и PWA не ломаются", () => {
    expect(LEGACY_REDIRECTS).toEqual({
      "/transactions": "/finance/transactions",
      "/accounts": "/finance/accounts",
      "/overview": "/finance/overview",
      "/investments": "/finance/investments",
      "/debts": "/finance/debts",
      "/import": "/finance/import",
      "/categories": "/finance/categories",
    });
  });

  it("isTabActive держит вкладку «Финансы» активной на вложенных экранах", () => {
    expect(isTabActive("/finance", "/finance/transactions")).toBe(true);
  });
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd web && npx vitest run src/lib/nav.test.ts`
Expected: FAIL — `FINANCE_TABS is not defined`

- [ ] **Step 3: Переписать `web/src/lib/nav.ts`**

```ts
export const PRIMARY_TABS: NavItem[] = [
  { to: "/", label: "Пульт", icon: "home" },
  { to: "/finance", label: "Финансы", icon: "wallet" },
  { to: "/goals", label: "Цели", icon: "target" },
  { to: "/settings", label: "Настройки", icon: "settings" },
];

// Заполнится в Фазах 2–3: Неделя, Люди, Решения, Видение.
export const MORE_ITEMS: NavItem[] = [];

export const FINANCE_TABS: NavItem[] = [
  { to: "/finance/overview", label: "Обзор", icon: "chart" },
  { to: "/finance/transactions", label: "Операции", icon: "transfer" },
  { to: "/finance/accounts", label: "Счета", icon: "wallet" },
  { to: "/finance/categories", label: "По категориям", icon: "chart" },
  { to: "/finance/investments", label: "Инвестиции", icon: "trend" },
  { to: "/finance/debts", label: "Долги", icon: "scale" },
  { to: "/finance/import", label: "Импорт C24", icon: "import" },
];

export const LEGACY_REDIRECTS: Record<string, string> = {
  "/transactions": "/finance/transactions",
  "/accounts": "/finance/accounts",
  "/overview": "/finance/overview",
  "/investments": "/finance/investments",
  "/debts": "/finance/debts",
  "/import": "/finance/import",
  "/categories": "/finance/categories",
};
```

- [ ] **Step 4: Создать `web/src/pages/Finance.tsx`**

```tsx
import { NavLink, Outlet } from "react-router-dom";
import { FINANCE_TABS } from "../lib/nav";

export default function Finance() {
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-3 text-lg font-semibold">Финансы</h1>
      <nav className="-mx-4 mb-4 flex gap-1.5 overflow-x-auto px-4 pb-1 md:mx-0 md:flex-wrap md:px-0">
        {FINANCE_TABS.map(t => (
          <NavLink key={t.to} to={t.to} className={({ isActive }) =>
            `shrink-0 rounded-lg px-3 py-1.5 text-sm ${isActive
              ? "bg-accent-dim font-semibold text-accent"
              : "border border-line text-dim hover:text-ink"}`}>
            {t.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}
```

Внутренние страницы (`Overview`, `Transactions`, …) уже имеют собственный `p-4 md:p-6` и заголовок — у них внешний паддинг и `<h1>` убрать, чтобы не было двойной рамки и двух заголовков.

- [ ] **Step 5: Переписать роуты в `web/src/App.tsx`**

```tsx
        <Route path="/" element={<Pult />} />
        <Route path="/finance" element={<Finance />}>
          <Route index element={<Navigate to="/finance/overview" replace />} />
          <Route path="overview" element={<Overview />} />
          <Route path="transactions" element={<Transactions />} />
          <Route path="accounts" element={<Accounts />} />
          <Route path="categories" element={<Categories />} />
          <Route path="investments" element={<Investments />} />
          <Route path="debts" element={<Debts />} />
          <Route path="import" element={<ImportC24 />} />
        </Route>
        <Route path="/goals" element={<Goals />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/calibrate" element={<Calibrate />} />
        {Object.entries(LEGACY_REDIRECTS).map(([from, to]) => (
          <Route key={from} path={from} element={<Navigate to={to} replace />} />
        ))}
        {/* Архив: из навигации убраны (§2), по прямому адресу доступны. */}
        <Route path="/tasks" element={<Tasks />} />
        <Route path="/notes" element={<Notes />} />
```

- [ ] **Step 6: Скрыть кнопку «Ещё» при пустом MORE_ITEMS**

В `web/src/components/Layout.tsx` — рендерить кнопку «Ещё» и лист только при `MORE_ITEMS.length > 0`.

- [ ] **Step 7: Прогнать гейты**

Run: `cd web && npx tsc --noEmit && npx vitest run && npm run build`
Expected: всё зелёное.

- [ ] **Step 8: Коммит**

```bash
git add web/src/lib/nav.ts web/src/lib/nav.test.ts web/src/pages/Finance.tsx web/src/App.tsx web/src/components/Layout.tsx web/src/pages/
git commit -m "feat(phase1): навигация из четырёх пунктов, финансы одним разделом"
```

---

### Task 9: Пульт — Утренний счёт

**Files:**
- Create: `web/src/lib/metrics.ts`, `web/src/lib/metrics.test.ts`, `web/src/components/MetricCard.tsx`, `web/src/components/MoveCard.tsx`
- Modify: `web/src/pages/Pult.tsx`, `web/src/api/client.ts`
- Test: `web/src/lib/metrics.test.ts`

**Interfaces:**
- Consumes: `GET /metrics`, `POST /visits/today`, `GET /moves/today`, `GET /obligations`, `GET /goals`.
- Produces: `metrics.ts` → `scoreLine(metrics): {green: number, total: number}`, `rivalMarkPct(my, rival, direction): number` (позиция отметки соперника на шкале 0..100), `standing(metric): "впереди" | "догоняешь" | "—"`.

- [ ] **Step 1: Написать падающий тест**

`web/src/lib/metrics.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { rivalMarkPct, scoreLine, standing, type MetricT } from "./metrics";

const m = (over: Partial<MetricT> = {}): MetricT => ({
  id: "1", title: "Норма сбережений", unit: "%", source: "finance_auto",
  auto_kind: "savings_rate", my_value: "22", rival_kind: "target",
  rival_label: "таргет 30%", rival_value: "30", direction: "higher_wins",
  is_green: false, hint: "", ...over,
});

describe("scoreLine", () => {
  it("считает зелёные из всех", () => {
    expect(scoreLine([m({ is_green: true }), m(), m({ is_green: true })]))
      .toEqual({ green: 2, total: 3 });
  });
  it("пустое табло — 0 из 0, а не падение", () => {
    expect(scoreLine([])).toEqual({ green: 0, total: 0 });
  });
});

describe("standing", () => {
  it("зелёная — впереди", () => expect(standing(m({ is_green: true }))).toBe("впереди"));
  it("красная — догоняешь", () => expect(standing(m())).toBe("догоняешь"));
  it("без значения — прочерк", () => {
    expect(standing(m({ my_value: null }))).toBe("—");
  });
});

describe("rivalMarkPct", () => {
  it("соперник впереди — отметка правее моего значения", () => {
    expect(rivalMarkPct("22", "30", "higher_wins")).toBeGreaterThan(50);
  });
  it("равные значения дают середину", () => {
    expect(rivalMarkPct("30", "30", "higher_wins")).toBe(50);
  });
  it("для lower_wins шкала переворачивается", () => {
    expect(rivalMarkPct("900", "1000", "lower_wins")).toBeGreaterThan(50);
  });
  it("нули и null не ломают шкалу", () => {
    expect(rivalMarkPct(null, "30", "higher_wins")).toBe(50);
    expect(rivalMarkPct("0", "0", "higher_wins")).toBe(50);
  });
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd web && npx vitest run src/lib/metrics.test.ts`
Expected: FAIL — модуль не найден.

- [ ] **Step 3: Реализовать `web/src/lib/metrics.ts`**

```ts
export type MetricT = {
  id: string; title: string; unit: string; source: "manual" | "finance_auto";
  auto_kind: string | null; my_value: string | null;
  rival_kind: string; rival_label: string; rival_value: string | null;
  direction: "higher_wins" | "lower_wins"; is_green: boolean; hint: string;
};

export function scoreLine(metrics: MetricT[]): { green: number; total: number } {
  return { green: metrics.filter(m => m.is_green).length, total: metrics.length };
}

export function standing(m: MetricT): "впереди" | "догоняешь" | "—" {
  if (m.my_value === null || m.rival_value === null) return "—";
  return m.is_green ? "впереди" : "догоняешь";
}

/** Позиция отметки соперника на шкале 0..100, где 50 — моё значение.
 *  Шкала относительная: важен разрыв, а не абсолютные единицы. */
export function rivalMarkPct(
  my: string | null, rival: string | null, direction: MetricT["direction"],
): number {
  const a = Number(my), b = Number(rival);
  if (my === null || rival === null || !Number.isFinite(a) || !Number.isFinite(b)) return 50;
  const scale = Math.max(Math.abs(a), Math.abs(b));
  if (scale === 0) return 50;
  const lead = ((b - a) / scale) * 50;          // соперник впереди → положительное
  const signed = direction === "higher_wins" ? lead : -lead;
  return Math.max(0, Math.min(100, 50 + signed));
}
```

- [ ] **Step 4: Прогнать тест**

Run: `cd web && npx vitest run src/lib/metrics.test.ts`
Expected: PASS (9 passed)

- [ ] **Step 5: Написать `web/src/components/MetricCard.tsx`**

Карточка формата §4.2.3 — «счёт», а не «состояние»:

```tsx
import { rivalMarkPct, standing, type MetricT } from "../lib/metrics";

export default function MetricCard({ m }: { m: MetricT }) {
  const mark = rivalMarkPct(m.my_value, m.rival_value, m.direction);
  const state = standing(m);
  return (
    <div className={`rounded-xl border bg-srf p-3 ${m.is_green ? "border-accent/40" : "border-line"}`}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-medium">{m.title}</span>
        <span className={`text-xs ${m.is_green ? "text-accent" : state === "—" ? "text-dim" : "text-neg"}`}>
          {state}
        </span>
      </div>
      <div className="mt-1 flex items-baseline justify-between text-sm">
        <span className="font-semibold">
          ты {m.my_value === null ? "—" : `${m.my_value} ${m.unit}`}
        </span>
        <span className="text-dim">
          соперник {m.rival_value === null ? "—" : `${m.rival_value} ${m.unit}`}
          {m.rival_label && ` (${m.rival_label})`}
        </span>
      </div>
      <div className="relative mt-2 h-1.5 rounded bg-srf2">
        <span className={`block h-full rounded ${m.is_green ? "bg-accent/70" : "bg-neg/70"}`}
          style={{ width: "50%" }} />
        <span className="absolute top-[-3px] h-3 w-0.5 bg-ink" style={{ left: `${mark}%` }} />
      </div>
      {m.hint && <div className="mt-1 text-xs text-dim">{m.hint}</div>}
    </div>
  );
}
```

- [ ] **Step 6: Переписать `web/src/pages/Pult.tsx`**

Порядок блоков строго по §4.2: строка счёта → ход дня → метрики → обязательства.

```tsx
export default function Pult() {
  const visit = useQuery({ queryKey: ["visit"], queryFn: () => api.post<VisitT>("/visits/today") });
  const metrics = useQuery({ queryKey: ["metrics"], queryFn: () => api.get<MetricT[]>("/metrics") });
  const move = useQuery({ queryKey: ["move-today"], queryFn: () => api.get<MoveT | null>("/moves/today") });
  const obligations = useQuery({ queryKey: ["obligations"], queryFn: () => api.get<ObligationsT>("/obligations") });
  const score = scoreLine(metrics.data ?? []);
  // ...
}
```

Разметка:

```tsx
    <div className="p-4 md:p-6">
      <div className="mb-3 text-sm">
        <span className="font-semibold">Зелёных метрик: {score.green} из {score.total}</span>
        <span className="text-dim"> · Стрик: {visit.data?.streak_days ?? 0} дней
          (рекорд {visit.data?.record_days ?? 0})</span>
      </div>

      <MoveCard move={move.data ?? null} />

      <div className="mt-3 flex flex-col gap-2 md:max-w-xl">
        {(metrics.data ?? []).map(m => <MetricCard key={m.id} m={m} />)}
      </div>

      <button onClick={() => nav("/obligations")}
        className={`mt-3 w-full rounded-xl border px-4 py-3 text-left md:max-w-xl ${
          obligations.data?.over_limit ? "border-neg/50" : "border-line"} bg-srf`}>
        <span className="text-sm font-medium">Обязательства</span>
        <span className={`ml-2 text-sm font-semibold ${obligations.data?.over_limit ? "text-neg" : ""}`}>
          {obligations.data?.count ?? 0} / {obligations.data?.limit ?? 5}
        </span>
        {obligations.data?.over_limit && (
          <span className="block text-xs text-neg">перегруз — что снимешь?</span>
        )}
      </button>
    </div>
```

`MoveCard` (`web/src/components/MoveCard.tsx`) показывает цепочку и кнопку:

```tsx
      <div className="text-xs text-dim">
        {move.title} → {move.goal_week_target || "цель недели не задана"} → {move.goal_year_vision}
      </div>
```

Пустое состояние — CTA «Выбрать ход дня»: выбор цели из `GET /goals` и одна строка ввода, затем `POST /moves`.

- [ ] **Step 7: Проверить 390px**

Открыть Пульт в браузере при ширине 390 и убедиться, что горизонтального скролла нет, а блоки идут в порядке §4.2.

- [ ] **Step 8: Гейты и коммит**

```bash
cd web && npx tsc --noEmit && npx vitest run && npx oxlint src && npm run build
git add web/src/lib/metrics.ts web/src/lib/metrics.test.ts web/src/components/MetricCard.tsx web/src/components/MoveCard.tsx web/src/pages/Pult.tsx web/src/api/client.ts
git commit -m "feat(phase1): Пульт — Утренний счёт"
```

---

### Task 10: Празднование

**Files:**
- Create: `web/src/components/Celebration.tsx`
- Modify: `web/src/components/MoveCard.tsx`, `web/src/index.css` (или `theme.css` — куда репозиторий кладёт keyframes)

**Interfaces:**
- Produces: `<Celebration text="День закрыт. Стрик: 12" onDone={() => …} />` — показывается 1.4 с, уважает `prefers-reduced-motion` (без анимации, только текст), без звука.

- [ ] **Step 1: Реализовать компонент**

```tsx
import { useEffect } from "react";

const DURATION_MS = 1400;   // §4.6: короче полутора секунд

export default function Celebration({ text, onDone }: { text: string; onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, DURATION_MS);
    return () => clearTimeout(t);
  }, [onDone]);
  return (
    <div role="status" aria-live="polite"
      className="fixed inset-x-0 bottom-24 z-50 flex justify-center px-4">
      <div className="rounded-xl border border-accent/50 bg-accent-dim px-4 py-2 text-sm font-semibold text-accent motion-safe:animate-[celebrate_1.4s_ease-out]">
        {text}
      </div>
    </div>
  );
}
```

Keyframes рядом с остальными стилями темы:

```css
@keyframes celebrate {
  0%   { transform: translateY(8px) scale(0.96); opacity: 0; }
  20%  { transform: translateY(0)   scale(1);    opacity: 1; }
  80%  { opacity: 1; }
  100% { opacity: 0; }
}
```

`motion-safe:` в Tailwind уже завязан на `prefers-reduced-motion` — при включённом «уменьшить движение» останется статичная плашка.

- [ ] **Step 2: Подключить к «Сделано»**

В `MoveCard` после успешного `POST /moves/{id}/done` показать `<Celebration text={`День закрыт. Стрик: ${streak}`} />`.

- [ ] **Step 3: Гейты и коммит**

```bash
cd web && npx tsc --noEmit && npx vitest run && npm run build
git add web/src/components/Celebration.tsx web/src/components/MoveCard.tsx web/src/theme.css
git commit -m "feat(phase1): празднование закрытого дня"
```

---

### Task 11: Цели — каскад, фильтр, обязательства (UI)

**Files:**
- Create: `web/src/lib/goalFilter.ts`, `web/src/lib/goalFilter.test.ts`, `web/src/components/GoalFilterDialog.tsx`, `web/src/pages/Obligations.tsx`
- Modify: `web/src/pages/Goals.tsx`, `web/src/components/GoalModal.tsx`, `web/src/api/client.ts`

**Interfaces:**
- Produces: `goalFilter.ts` → `QUESTIONS: {key, text}[]` (4 вопроса §4.4 дословно), `verdict(answers): {failed: string[], text: string}`.

- [ ] **Step 1: Написать падающий тест**

`web/src/lib/goalFilter.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { QUESTIONS, verdict } from "./goalFilter";

const ALL_YES = { has_score: true, long_horizon: true, matches_values: true, uses_top_talents: true };

describe("фильтр 4 вопросов", () => {
  it("вопросы заданы дословно по спеке", () => {
    expect(QUESTIONS.map(q => q.text)).toEqual([
      "Здесь можно вести счёт и есть соперник?",
      "Это строится на 1–3 года, а не разовый тренд?",
      "Это не противоречит моим ценностям?",
      "Здесь нужны мои сильные стороны (топ-10), а не слабые?",
    ]);
  });

  it("все «да» — фильтр пройден", () => {
    expect(verdict(ALL_YES).failed).toEqual([]);
  });

  it("одно «нет» — приговор с точной формулировкой", () => {
    const v = verdict({ ...ALL_YES, has_score: false });
    expect(v.failed).toEqual(["has_score"]);
    expect(v.text).toContain("Скорее всего, это чужая игра.");
  });

  it("несколько «нет» перечисляются", () => {
    expect(verdict({ ...ALL_YES, has_score: false, matches_values: false }).failed)
      .toEqual(["has_score", "matches_values"]);
  });
});
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `cd web && npx vitest run src/lib/goalFilter.test.ts`
Expected: FAIL — модуль не найден.

- [ ] **Step 3: Реализовать `web/src/lib/goalFilter.ts`**

```ts
export type FilterAnswers = {
  has_score: boolean; long_horizon: boolean;
  matches_values: boolean; uses_top_talents: boolean;
};

export const QUESTIONS: { key: keyof FilterAnswers; text: string; failLabel: string }[] = [
  { key: "has_score", text: "Здесь можно вести счёт и есть соперник?",
    failLabel: "здесь нельзя вести счёт" },
  { key: "long_horizon", text: "Это строится на 1–3 года, а не разовый тренд?",
    failLabel: "это разовый тренд, а не 1–3 года" },
  { key: "matches_values", text: "Это не противоречит моим ценностям?",
    failLabel: "это против твоих ценностей" },
  { key: "uses_top_talents", text: "Здесь нужны мои сильные стороны (топ-10), а не слабые?",
    failLabel: "здесь нужны твои слабые стороны" },
];

export function verdict(a: FilterAnswers): { failed: (keyof FilterAnswers)[]; text: string } {
  const failed = QUESTIONS.filter(q => !a[q.key]).map(q => q.key);
  if (failed.length === 0) return { failed, text: "" };
  const labels = QUESTIONS.filter(q => failed.includes(q.key)).map(q => q.failLabel);
  return {
    failed,
    text: `Эта цель провалила фильтр: ${labels.join(", ")}. Скорее всего, это чужая игра.`,
  };
}
```

- [ ] **Step 4: Диалог фильтра**

`GoalFilterDialog.tsx`: 4 переключателя да/нет; при наличии «нет» — приговор из `verdict().text` и кнопки `[Не брать]` `[Беру осознанно]`. Вторая отправляет цель с `filter.override_conscious = true`.

- [ ] **Step 5: Каскад в форме и на карточке цели**

Форма: сфера → видение года (обязательное) → веха квартала → цель недели → альтернативные пути (список строк, подсказка «минимум два альтернативных пути — какой эффективнее?»). Карточка цели показывает каскад вертикально сверху вниз: год → квартал → неделя. Цель с `out_of_filter` получает серый бейдж «вне фильтра», с `stale` — строку «Цель без движения 3 недели — она ещё та?».

- [ ] **Step 6: Экран обязательств**

`Obligations.tsx`: список активных с кнопкой «✓ снять», счётчик `X / 5` (красный при перегрузе), форма добавления. На 409 показывается диалог: список активных с радиокнопками «снять это» либо кнопка «Беру осознанно» (повтор запроса с `force: true`).

- [ ] **Step 7: Гейты и коммит**

```bash
cd web && npx tsc --noEmit && npx vitest run && npx oxlint src && npm run build
git add web/src/lib/goalFilter.ts web/src/lib/goalFilter.test.ts web/src/components/GoalFilterDialog.tsx web/src/pages/Goals.tsx web/src/components/GoalModal.tsx web/src/pages/Obligations.tsx web/src/api/client.ts
git commit -m "feat(phase1): каскад целей, фильтр 4 вопросов и обязательства в UI"
```

---

### Task 12: Импорт C24 — правила и предупреждение о дубликатах (§5)

**Files:**
- Modify: `api/app/routers/imports.py`, `web/src/pages/ImportC24.tsx`
- Test: `api/tests/test_import_rules.py`

**Interfaces:**
- Consumes: существующие `MerchantRule` (`merchant_norm` → `category_id`) и флаг `learn` в overrides — механика §5 уже реализована в срезе 0007.
- Produces: подтверждение покрытия §5 тестами; кнопка «создать правило для этого получателя?» одним нажатием без формы.

- [ ] **Step 1: Написать тест, фиксирующий требования §5**

`api/tests/test_import_rules.py` — три проверки:
1. операция без категории прогоняется по `MerchantRule` и получает категорию;
2. правило создаётся одним флагом `learn` без дополнительной формы;
3. дубликат по (дата, сумма, получатель) **предупреждает, но не блокирует** — строка помечена `duplicate: true`, при этом остаётся импортируемой, если пользователь не снял галочку.

- [ ] **Step 2: Прогнать и закрыть обнаруженные пробелы**

Run: `cd api && uv run pytest tests/test_import_rules.py -q`
Если пункт 3 падает (дубликаты блокируются) — поправить `imports.py` так, чтобы дубликат был предупреждением.

- [ ] **Step 3: UI-кнопка правила**

В `ImportC24.tsx` при ручном выборе категории рядом появляется кнопка «создать правило для этого получателя?» — один тап, без формы, ставит `learn: true` для этой строки.

- [ ] **Step 4: Коммит**

```bash
git add api/app/routers/imports.py api/tests/test_import_rules.py web/src/pages/ImportC24.tsx
git commit -m "feat(phase1): правила категоризации и мягкие дубликаты при импорте"
```

---

### Task 13: Гейты, миграция на прод, чек критериев приёмки

**Files:**
- Modify: `README.md` (раздел про новую навигацию), `docs/superpowers/plans/2026-08-16-forge-phase1.md` (отметки выполнения)

- [ ] **Step 1: Полные гейты**

```bash
cd api && uv run pytest -q
cd web && npx tsc --noEmit && npx vitest run && npx oxlint src && npm run build
```
Expected: всё зелёное, новых предупреждений oxlint нет.

- [ ] **Step 2: Проверка дрейфа миграций**

```bash
cd api && uv run alembic upgrade head && uv run alembic check
```
Expected: «No new upgrade operations detected».

- [ ] **Step 3: Мобильная проверка**

Пульт на 390px: горизонтального скролла нет, блоки в порядке §4.2, обязательства и метрики читаются.

- [ ] **Step 4: Чек критериев приёмки §4.7**

- [ ] Навигация ≤ 8 пунктов; финансы — один раздел
- [ ] Пульт: строка счёта, ход дня с цепочкой, ≥3 авто-метрики со счётом, обязательства X/5
- [ ] Метрики считаются корректно (юнит-тесты на день-к-дню и savings_rate, включая месяц без доходов → «—», не деление на ноль)
- [ ] Фильтр 4 вопросов работает, override фиксируется
- [ ] Стрик и рекорд работают, таймзона Europe/Berlin учтена
- [ ] Mobile: Пульт читается на 390px без горизонтального скролла

- [ ] **Step 5: Деплой**

```bash
git push origin <ветка>:main
ssh forge-oracle@136.67.120.50 'cd ~/forge && ./scripts/deploy.sh'
ssh forge-oracle@136.67.120.50 'cd ~/forge && docker compose -f docker-compose.prod.yml exec -T api uv run python -m app.seed'
```
Проверить: `/api/health` 200, `alembic current` = `0010 (head)`, метрики на Пульте отрисовались.

---

## Самопроверка плана

**Покрытие спеки:**

| Требование | Задача |
|---|---|
| §4.1 навигация ≤8, финансы одним разделом | Task 8 |
| §2 убрать Задачи/Заметки, не терять данные | Task 8 (решение 2) |
| §3 модель данных Фазы 1 | Task 1 |
| §4.2 Пульт: счёт, ход дня, метрики, обязательства, стрик | Tasks 4, 5, 6, 9 |
| §4.3 четыре авто-метрики | Tasks 2, 3 |
| §4.4 фильтр 4 вопросов | Tasks 7, 11 |
| §4.5 каскад | Tasks 7, 11 |
| §4.6 празднование | Task 10 |
| §5 импорт: правила, дубликаты-предупреждения | Task 12 |
| §8 тесты метрик, инварианта, стрика | Tasks 2, 4, 6 |
| §4.7 критерии приёмки | Task 13 |

**Не входит в Фазу 1 (по спеке):** `WeekReview`, `Person`, `Decision`, `VisionIteration`, `Season` — Фазы 2 и 3, только по команде пользователя.
