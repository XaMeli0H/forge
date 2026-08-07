# Срез 6: Хвосты (полировка среза 5) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`).

**Goal:** Довести срез 5 «как задумано»: линия «вложено» на графике Обзора (P&L во времени), закрыть утечку маски в Sidebar/Пульте, сделать `/summary` устойчивым к падению НБУ, и закрыть мелкие находки финального ревью.

**Tech Stack:** Python 3.13 / FastAPI / SQLAlchemy async / Alembic / Postgres; React 19 / Vite / TS / Tailwind v4 / TanStack Query / vitest.

## Global Constraints
- Деньги — минорные целые. База EUR. `investment_value_log.value_base_minor`/`cost_base_minor` фиксируются по курсу на момент записи (не «дрожат»).
- Все денежные рендеры на фронте — через `maskMoney(..., settings.hideBalance)`. Токены `border-line bg-srf bg-srf2 text-dim text-ink bg-accent text-neg`.
- fx: `await fx.to_eur_minor(amount_minor, currency, on: date) -> (base, rate)`; кидает `fx.FxUnavailable`. Импорт `from app import fx` (мокабельно).
- Тесты: backend `cd api && uv run pytest -q` (Postgres :5433 поднят, asyncio_mode=auto); frontend `cd web && npx vitest run` + `npm run build`. Коммиты частые, короткие conventional-сообщения без co-author-трейлера. Ветка `slice-6`.
- `investment_value_log` в dev-БД сейчас пуст → бэкфилл `cost_base_minor` не требуется.

---

### Task 1: `cost_base_minor` в investment_value_log (модель + миграция 0006 + запись)
**Files:** Modify `api/app/models.py` (+колонка), Create `api/alembic/versions/0006_value_log_cost_base.py`, Modify `api/app/investments_service.py` (refresh пишет cost_base), `api/app/routers/investments.py` (`_log_value` пишет cost_base). Test: `api/tests/test_investments_service.py`, `test_investments_api.py`.
**Interfaces:** `InvestmentValueLog.cost_base_minor: int` (BigInteger, NOT NULL, default 0). Везде, где пишется `InvestmentValueLog`, добавить `cost_base_minor` = `fx.to_eur_minor(cost_minor, currency, date.today())[0]` (в том же try, что value_base; при FxUnavailable — строку лога пропустить целиком, как сейчас). Миграция 0006 (`down_revision="0005"`) add_column с server_default '0'.
- TDD: refresh пишет строку лога с корректным cost_base_minor (мок fx); manual value change тоже. Прогнать `uv run pytest -q`.

### Task 2: cost-серия + `/series` отдаёт `cost_base_minor`
**Files:** Modify `api/app/series_service.py`, `api/app/routers/series.py`. Test: `test_series.py`, `test_series_api.py`.
**Interfaces:** `investment_cost_series(s, investment_id, since, until, step)` и `investments_cost_series(s, since, until, step)` — forward-fill `cost_base_minor` по активным позициям (зеркало value-серий). В `/series`: для `entity in {investments, investment:<id>}` каждая точка получает доп. поле `cost_base_minor` (из cost-серии, выровнено по той же сетке); для `capital`/`account:`/`pocket:` — поле отсутствует/`null`.
- TDD: `/series?entity=investments` возвращает точки с `value_base_minor` И `cost_base_minor`; `entity=capital` — без cost.

### Task 3: линия «вложено» (пунктир) на графике Обзора
**Files:** Modify `web/src/lib/chartPath.ts` (или доп. функция), `web/src/components/CapitalChart.tsx`, `web/src/pages/Overview.tsx`, `web/src/api/client.ts` (тип точки серии +`cost_base_minor?: number`). Test: `chartPath.test.ts`.
**Interfaces:** Тип точки серии `{at:string; value_base_minor:number; cost_base_minor?:number}`. `CapitalChart` принимает точки; если у точек есть `cost_base_minor` — рисует ВТОРУЮ линию пунктиром (recessive/`text-dim`, как «вложено» в макете B) в том же масштабе, что и стоимость (общий min/max по обоим рядам). Легенда/подпись: «стоимость» (акцент) / «вложено» (пунктир). Пустой cost → рисуем только стоимость (как сейчас). Масштаб buildPath учитывает оба ряда.
- TDD: `buildPath`/новая функция масштабирует по объединённому диапазону value+cost; отсутствие cost — безопасно (только value).
- Прогнать `npx vitest run` + `npm run build`.

### Task 4: маска долгов/«потрачено» в Sidebar и Пульте
**Files:** Modify `web/src/components/Sidebar.tsx`, `web/src/pages/Pult.tsx`. Test: если есть выносимая чистая функция — покрыть; иначе build+vitest зелёные.
**Interfaces:** Все суммы строк «долги» (`+lent`/`−borrowed`) и «этот месяц/за месяц потрачено» рендерить через `maskMoney(minor, "EUR", settings.hideBalance)` (сохранив цвет accent/neg и знак), чтобы под `hideBalance` было `••• €`. Проверить, что не осталось `formatMinor(...)` для этих сумм в обоих файлах.
- Прогнать `npx vitest run` + `npm run build`.

### Task 5: `/summary` устойчив к падению НБУ (частичный вместо 503)
**Files:** Modify `api/app/routers/summary.py`. Test: `test_summary_api.py`.
**Interfaces:** В блоке инвестиций: EUR-позиции суммировать всегда; для не-EUR конвертировать через fx, но при `fx.FxUnavailable` — НЕ ронять весь `/summary` (503). Вместо этого вернуть `investments` с посчитанной EUR-частью + флаг `"fx_partial": true` (и не учитывать неконвертированные в total-инвестиций, либо `"stale": true`). Дашборд не должен падать из-за курса. (Существующее поведение display-валюты не менять.)
- TDD: мок fx кидает FxUnavailable для не-EUR позиции → `/summary` HTTP 200, `investments.fx_partial == true`, EUR-часть присутствует. EUR-только позиции → без флага, как раньше.

### Task 6: мелочи ревью — `is_active` в капитал-серии + guard `quantity=None`
**Files:** Modify `api/app/series_service.py` (`accounts_total_series`/`account` — не относится; речь про капитал), `api/app/investments_service.py`. Test: `test_series.py`, `test_investments_service.py`.
**Interfaces:**
- `accounts_total_series` должен суммировать только активные счета (join `Account.is_active`), чтобы «Капитал» из `/series` совпадал с `balance_base_minor` из `/summary` (который уже фильтрует is_active). TDD: неактивный счёт с транзакциями не входит в accounts_total_series.
- `refresh_prices`: в выборку stock-позиций добавить `Investment.quantity.is_not(None)` (или guard перед `Decimal(inv.quantity)`), чтобы не падать при `quantity=None`. TDD: активная stock-позиция с `quantity=None` и ticker — refresh её пропускает/не падает.

---

## Порядок и self-review
Порядок: T1 → T2 → T3 (линия вложено, цепочка) → T4 → T5 → T6. Каждая задача — рабочее ПО. Self-review покрытия: линия «вложено» (T1-T3), утечка маски (T4), 503-устойчивость (T5), находки ревью is_active/quantity (T6). Журнал прогресса — `.superpowers/sdd/<plan-basename>/progress.md`.
