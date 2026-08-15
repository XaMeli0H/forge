# LifeForge v1 — мастер-план релиза (для исполнения после очистки чата)

Дата: 2026-08-15. Статус: дизайн согласован пользователем, готово к реализации.
Один **большой релиз** «LifeForge»: новая система тем + Цели + Задачи + Заметки + виджеты Пульта.
Строим по паттернам репо, фазами; собираем и деплоим одной поставкой.

---

## 0. Контекст (не потерять)

- **Прод:** https://ruslan-forge.duckdns.org · логин `ruslan` (пароль — со среза 7, в git НЕ пишем; если забыт — сгенерить новый argon2, вписать `$$`-экранированным в VM `.env`, рестарт api).
- **VM:** `forge-oracle@136.67.120.50`, репо `~/forge` (main), деплой `cd ~/forge && ./scripts/deploy.sh` (git pull → пересборка web → docker up → `alembic upgrade head`).
- **Dev:** `docker compose up -d db` (Postgres :5433, нужен Docker Desktop). Тесты: `cd api && uv run pytest` (нужна БД finance_test; при ошибке `cannot drop table ... depends` — `docker compose exec -T db psql -U finance -d postgres -c "DROP DATABASE IF EXISTS finance_test WITH (FORCE);"`). Web: `cd web && npm test && npm run build`, линт `npm run lint`.
- **Конвенции:** деньги — минорные целые, base EUR; api pytest `asyncio_mode=auto`, conftest создаёт таблицы из `Base.metadata` (миграции в тестах не гоняются); web — юниты только чистой логики в `src/lib` (компонентных нет); иконки — `web/src/components/AppIcon.tsx` (SVG без зависимостей); данные навигации — `web/src/lib/nav.ts` (PRIMARY_TABS 4 + MORE_ITEMS); ветка на срез от main, ff-merge, коммиты с `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- **Последняя миграция:** `0007_merchant_rule`. Следующая — `0008`.
- **Мокапы дизайна:** `~/conductor/workspaces/Новая папка/suva/lifeforge-*.png` (all10 / tesla / fulls).
- **Вне релиза:** авто-импорт C24 (ветка `001-c24-auto-import`, дормант — GoCardless закрыл регистрацию). Spec Kit стоит в репо на той ветке, не в main.

---

## Фаза 1 · Система тем (фундамент, делать первой)

**Решение:** две темы, переключение в Настройках, дефолт **Aurora Glass**; **OLED Neon** — вторая. Зелёный Forge уходит.

**Палитры:**
- **Aurora Glass (default):** `--bg:#0b1220` (+ радиальный градиент на body), `--srf:rgba(255,255,255,.06)` (стекло), `--srf2:rgba(255,255,255,.09)`, `--line:rgba(255,255,255,.12)`, `--ink:#eaf0ff`, `--dim:#8aa0c0`, `--acc:#58e0c8`, `--acc-dim:#123b39`, `--neg:#f2949a`.
- **OLED Neon:** `--bg:#000000`, `--srf:#0c0c0c`, `--srf2:#141414`, `--line:#1c1c1c`, `--ink:#f0f0f0`, `--dim:#6a6a6a`, `--acc:#b6ff3a`, `--acc-dim:#1f2a0c`, `--neg:#e09088`.

**Как:** в `web/src/theme.css` — `@theme { --color-bg: var(--bg); --color-srf: var(--srf); ... }` (все `--color-*` = соответствующая `var(--x)`); палитры задать на `:root,[data-theme="aurora"]{...}` и `[data-theme="neon"]{...}`. Все существующие Tailwind-утилиты (`bg-srf`,`text-accent`,`border-line`…) перекрасятся сами. Для Aurora — `[data-theme="aurora"] body{background:radial-gradient(...) fixed}` + стекло за счёт translucent `--srf`.
- `web/index.html`: `<html lang="en" data-theme="aurora">` (дефолт до отрисовки).
- `web/src/settings/SettingsContext.tsx`: добавить `theme:"aurora"|"neon"` в `Settings` (default `"aurora"`), в `loadSettings` валидировать (иначе дефолт), `setTheme`; в `useLayoutEffect` — `document.documentElement.setAttribute("data-theme", settings.theme)`.
- `web/src/pages/Settings.tsx`: заменить заглушку «Скоро: тема» на блок **«Тема»** — два варианта Aurora/Neon со свотчами (кружки цветов), клик → `setTheme`.
- **Тесты (vitest):** `SettingsContext.test.ts` — theme по умолчанию `aurora`, сохраняется, битый/неизвестный → `aurora`.

## Фаза 2 · Цели (финансовые)

- **Модель `Goal`** (`api/app/models.py`): id(UUID), title(Text), target_minor(BigInt), currency(String3, "EUR"), due_date(Date null), pocket_id(FK accounts null — если задан, прогресс = баланс копилки), saved_minor(BigInt, ручной, если нет pocket), status(Text "active"/"done", default active), note(Text ""), created_at.
- **Миграция `0008`** (create table goal; можно вместе с task/note).
- **Чистая логика** `api/app/goals_calc.py`: `progress(saved, target) -> pct(0..100)`, `remaining(saved,target)`, `days_left(due_date, today)` → юнит-тесты `api/tests/test_goals_calc.py`.
- **Роутер** `api/app/routers/goals.py` (CRUD, `require_user`, include в main): GET список (с вычисленными saved/pct/remaining/days_left; saved = pocket.balance если pocket_id иначе saved_minor), POST, PATCH, DELETE, POST `/{id}/done`. Тесты `api/tests/test_goals.py`.
- **Фронт** `web/src/pages/Goals.tsx` + модалка (или инлайн-форма): список целей с прогресс-барами (как мокап «Цели»: title, saved/target, bar, %/осталось/до даты, «+ Цель»). Роут `/goals` в `App.tsx`. `api/client.ts` — типы/вызовы.

## Фаза 3 · Задачи

- **Модель `Task`:** id, title(Text), done(bool default false, server_default false), due_date(Date null), note(Text ""), created_at, done_at(DateTime null).
- Роутер `api/app/routers/tasks.py` (CRUD + PATCH toggle done → выставляет done_at). Тесты.
- Чистая логика `is_overdue(due_date, done, today)` → юнит.
- Фронт `web/src/pages/Tasks.tsx`: открытые + выполненные, чекбокс toggle, срок, просроченные `text-neg`. Роут `/tasks`.

## Фаза 4 · Заметки

- **Модель `Note`:** id, title(Text ""), body(Text), created_at, updated_at(DateTime).
- Роутер `api/app/routers/notes.py` (CRUD). Тесты.
- Фронт `web/src/pages/Notes.tsx`: карточки, добавить/править/удалить. Роут `/notes`.

## Фаза 5 · Пульт (виджеты)

`web/src/pages/Pult.tsx`: заменить заглушки «Задачи»/«Заметки» на живые виджеты + добавить «Цели»:
- **Цели** — верхняя цель + % (кольцо/бар), тап → `/goals`.
- **Задачи** — число открытых + ближайший срок, тап → `/tasks`.
- **Заметки** — последняя, тап → `/notes`.
Данные: запросить `/goals`,`/tasks`,`/notes` (limit) или расширить один эндпоинт; проще — отдельные лёгкие запросы.

## Фаза 6 · Навигация + иконки

- `web/src/lib/nav.ts`: в `MORE_ITEMS` добавить `Цели`(/goals), `Задачи`(/tasks), `Заметки`(/notes). В `Sidebar.tsx` — те же пункты.
- `web/src/components/AppIcon.tsx`: добавить иконки `target` (Цели), `check`/`checklist` (Задачи), `note` (Заметки).

## Фаза 7 · Гейты + деплой (весь релиз одной поставкой)

- `cd api && uv run pytest` (все зелёные) · `cd web && npm test && npm run build && npm run lint`.
- Симулятор (Playwright iPhone 390px, http через `python3 -m http.server` для статики или прод после деплоя): проверить обе темы, Цели/Задачи/Заметки, Пульт-виджеты, модалки (над баром, safe-area).
- Мерж всех фаз в `main` (ff), `git push`, деплой `./scripts/deploy.sh` (миграция 0008 применится). Приёмка на телефоне.

## YAGNI (в v1 НЕ делаем)
Напоминания/пуши по задачам, повторяющиеся задачи, подцели, вложения, шаринг, drag-сортировка, третья тема, авто-импорт C24.
