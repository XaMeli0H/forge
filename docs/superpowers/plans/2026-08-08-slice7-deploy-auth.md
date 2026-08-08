# Срез 7: Деплой + авторизация (Фаза A) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement the CODE tasks (T1–T5). T6 — ops-runbook (выполняется пользователем по шагам, не субагентом). Steps use checkbox (`- [ ]`).

**Goal:** Forge доступен с телефона откуда угодно, всегда онлайн, за $0/мес, приватно (логин).

**Architecture:** Прод — отдельный `docker-compose.prod.yml`: Caddy (авто-HTTPS для DuckDNS-домена) отдаёт статику `vite build` и реверс-проксирует `/api` на uvicorn; Postgres с томом. Авторизация — один пользователь, argon2-хеш, подписанный httpOnly-cookie (itsdangerous), `require_user` на всех data-роутах. Хостинг — Oracle Cloud Always Free VM (ops-runbook).

**Tech Stack:** FastAPI, passlib[argon2], itsdangerous, SQLAlchemy async, Postgres; React 19/Vite/TS; Caddy 2; Docker Compose.

## Global Constraints
- Один пользователь; учётка из env: `APP_USER`, `APP_PASSWORD_HASH` (argon2), `SESSION_SECRET`. Пароль в открытом виде НИГДЕ не хранится/не коммитится. Секреты — в gitignored `.env`.
- Сессия — подписанный **httpOnly+Secure+SameSite=Lax** cookie (itsdangerous), НЕ JWT.
- `require_user` — на ВСЕХ data-роутах (accounts, categories, transactions, pockets, debts, imports, summary, investments, series). Открыты только `/health` и `/auth/login`.
- Дев-режим (`docker-compose.yml`, Vite :5173) НЕ трогаем. Прод — только `docker-compose.prod.yml`.
- Фронт уже ходит на относительный `BASE="/api"` (same-origin в проде → CORS не нужен). `fetch` с `credentials: "include"` (для cookie).
- Тесты: backend `cd api && uv run pytest -q`; frontend `cd web && npx vitest run` + `npm run build`. Ветка `slice-7`. Коммиты короткие conventional.

---

### Task 1: Auth-ядро бэкенда (хеш, сессия, эндпоинты, require_user)
**Files:** Create `api/app/auth.py`, `api/app/routers/auth.py`, `api/tests/test_auth.py`; Modify `api/app/config.py` (+`app_user`, `app_password_hash`, `session_secret`), `api/app/main.py` (include auth router), `api/pyproject.toml` (+`passlib[argon2]`, `itsdangerous`).
**Interfaces (Produces):**
- `app.auth.hash_password(pwd: str) -> str`, `verify_password(pwd, hash) -> bool` (passlib argon2).
- `app.auth.sign_session(user: str) -> str`, `load_session(token: str) -> str | None` (itsdangerous `URLSafeTimedSerializer`, max_age напр. 30 дней).
- `app.auth.require_user(request: Request) -> str` — FastAPI dependency: читает cookie `forge_session`, `load_session`; валиден → возвращает user; иначе `HTTPException(401)`.
- CLI: `python -m app.auth hash <pwd>` печатает argon2-хеш (для заполнения `APP_PASSWORD_HASH`).
- Роуты: `POST /auth/login` {user,password} → 200 + Set-Cookie (httpOnly,Secure,SameSite=Lax,path=/) при верном user+hash; иначе 401 (+небольшая задержка). `POST /auth/logout` → 200, чистит cookie. `GET /auth/me` → 200 `{user}` если есть сессия, иначе 401.

- [ ] **Step 1: failing tests** (`test_auth.py`): `verify_password(hash_password("x"),...)`; `load_session(sign_session("u"))=="u"` и битый токен→None; `POST /auth/login` верный пароль → 200 и кука в ответе, неверный → 401; `GET /auth/me` без куки → 401, с кукой (после login) → 200. (Логин-хелпер: сначала POST /auth/login, потом использовать куку из клиента.) Для теста задать `settings.app_user`/`app_password_hash`/`session_secret` через monkeypatch/env.
- [ ] **Step 2:** run → FAIL. **Step 3:** реализовать `auth.py` (argon2 через `passlib.context.CryptContext(schemes=["argon2"])`; itsdangerous `URLSafeTimedSerializer(session_secret)`), `routers/auth.py`, config-поля, включить роутер в `main.py`, добавить deps в pyproject (`uv sync`). Cookie: `Secure` — в проде True; для локалки/тестов допускается флаг через env `COOKIE_SECURE` (default True; в dev-compose можно False). **Step 4:** run → PASS. **Step 5:** commit `feat: авторизация — argon2 + подписанная сессия + /auth/*`.

### Task 2: Защита всех data-роутов + авторизованный тест-клиент
**Files:** Modify `api/app/main.py` (навесить `require_user` на data-роутеры), `api/tests/conftest.py` (клиент авторизован). Test: `api/tests/test_auth.py` (добавить).
**Interfaces (Consumes):** `app.auth.require_user`.
- В `main.py`: включать data-роутеры с `dependencies=[Depends(require_user)]` (accounts/categories/transactions/pockets/debts/imports/summary/investments/series). `auth`-роутер и `/health` — без защиты.
- `conftest.py`: чтобы 150+ существующих тестов не падали с 401, в фикстуре `client` переопределить зависимость: `app.dependency_overrides[require_user] = lambda: "test"`. Отдельная фикстура/тест для РЕАЛЬНОЙ проверки (без оверрайда): data-роут без куки → 401, с логином → 200.
- [ ] **Steps (TDD):** тест: `GET /accounts` без авторизации (без оверрайда) → 401; после `POST /auth/login` → 200. Навесить deps. Обновить conftest. `uv run pytest -q` — зелёный (все прежние + новые). Commit `feat: require_user на всех data-роутах + авторизованный тест-клиент`.

### Task 3: Фронт — логин, guard, выход
**Files:** Create `web/src/pages/Login.tsx`, `web/src/components/AuthGuard.tsx`; Modify `web/src/api/client.ts` (credentials:"include" + обработка 401), `web/src/App.tsx` (роут `/login`, обернуть приватные роуты в AuthGuard), `web/src/components/Sidebar.tsx`/`Settings.tsx` (кнопка «Выйти»). Test: `web/src/lib/*` — вынести чистую функцию если есть; иначе vitest на хелпер + build.
**Interfaces:** api client `req()` добавляет `credentials: "include"`; при ответе 401 — бросает спец-ошибку/редиректит на `/login` (через событие или проверку в AuthGuard). `AuthGuard`: `useQuery(["me"], () => api.get("/auth/me"))`; `isError`(401) → `<Navigate to="/login">`; иначе children. `Login`: форма user+password → `api.post("/auth/login", {...})` → инвалидация `["me"]` + navigate `/`. Выход: `api.post("/auth/logout")` → navigate `/login`.
- [ ] **Steps:** TDD на чистую часть (напр. `is401(err)` хелпер в `web/src/lib/auth.ts` + тест). Реализовать Login/AuthGuard/logout по образцу существующих страниц/модалок. `npx vitest run` + `npm run build` зелёные. Commit `feat: фронт — логин, AuthGuard, выход`.

### Task 4: Прод-обвязка — compose.prod + Caddyfile + сборка + deploy
**Files:** Create `docker-compose.prod.yml`, `Caddyfile`, `scripts/deploy.sh`; Modify `web/Dockerfile` (build-stage → `dist`), `.env.example` (+прод-ключи). Test: `docker compose -f docker-compose.prod.yml config` валиден; локальный прод-smoke (см. ниже).
**Interfaces:**
- `docker-compose.prod.yml`: сервисы `db` (postgres+том), `api` (build ./api, `environment` из `.env`: DATABASE_URL, FINNHUB_API_KEY, APP_USER, APP_PASSWORD_HASH, SESSION_SECRET, COOKIE_SECURE=true; команда uvicorn), `caddy` (image caddy:2, порты 80/443, монтирует `Caddyfile` + `web/dist` + том для сертификатов, `environment: DOMAIN`). Без Node-контейнера в проде.
- `web/Dockerfile`: multi-stage — builder (`npm ci && npm run build`) → артефакт `dist`; в проде `dist` монтируется/копируется в caddy (через shared volume или COPY в отдельный образ). Проще: build-контейнер кладёт `dist` в bind-mount `./web/dist`, caddy отдаёт его.
- `Caddyfile`: `{$DOMAIN} { encode gzip; handle /api/* { reverse_proxy api:8000 }; handle { root * /srv/web/dist; try_files {path} /index.html; file_server }; header { Strict-Transport-Security "max-age=31536000"; X-Content-Type-Options nosniff; Referrer-Policy strict-origin-when-cross-origin } }`.
- `scripts/deploy.sh`: `set -e; git pull; docker compose -f docker-compose.prod.yml up -d --build; docker compose -f docker-compose.prod.yml exec -T api uv run alembic upgrade head`.
- [ ] **Steps:** написать файлы; `docker compose -f docker-compose.prod.yml config` — без ошибок; **локальный прод-smoke** (если Docker есть): поднять prod-стек с тестовым `DOMAIN=localhost` (или `:80`), собрать фронт, `curl` `/health` (200) и `/` (index.html), проверить `/api/auth/login` ставит куку. Commit `feat: прод-обвязка — compose.prod + Caddy + сборка + deploy.sh`.

### Task 5: PWA — установка с телефона по HTTPS
**Files:** Modify `web/public/manifest.webmanifest` (name/short_name/start_url/display/theme_color/icons), Create иконки `web/public/icon-192.png`,`icon-512.png` (если нет), Modify `web/index.html` (theme-color, apple-touch-icon). Test: манифест — валидный JSON с обязательными полями (vitest на JSON).
- [ ] **Steps:** проверить/дополнить манифест (display:"standalone", start_url:"/", корректные icons 192/512), иконки. vitest: манифест парсится и содержит name/icons/start_url/display. `npm run build` ок. Commit `feat: PWA-манифест/иконки для установки с телефона`.

### Task 6 (OPS-RUNBOOK, выполняет пользователь по шагам — НЕ субагент)
**Files:** Create `docs/deploy-runbook.md`.
Содержимое (я пишу документ, затем прохожу с тобой по шагам):
1. **Oracle VM:** создать Always Free инстанс (Ubuntu 22.04, ARM Ampere), Security List/firewall: открыть 22/80/443; на VM `ufw allow 80,443,22`.
2. **Docker:** установить docker + compose plugin на VM.
3. **DuckDNS:** зарегистрировать сабдомен + токен; указать на публичный IP VM; (опц.) cron обновления IP.
4. **Репо + .env:** `git clone`, создать `.env` (DOMAIN=<sub>.duckdns.org, DATABASE_URL, FINNHUB_API_KEY, APP_USER, APP_PASSWORD_HASH=`python -m app.auth hash <пароль>`, SESSION_SECRET=`openssl rand -hex 32`).
5. **Запуск:** `./scripts/deploy.sh`; Caddy сам возьмёт HTTPS-сертификат для домена.
6. **Перенос данных:** на dev `pg_dump`; на VM восстановить в Postgres-том; `alembic upgrade head`.
7. **Smoke с телефона:** открыть `https://<домен>`, залогиниться, увидеть данные, «Установить приложение» (PWA).
- [ ] Документ написан; прохождение — интерактивно с пользователем.

---
## Self-review
- Покрытие спеки: §4 auth→T1/T2; фронт→T3; §5 прод/Caddy→T4; §6 данные+§ops→T6; PWA→T5. Тесты→T1-T3/T5. Все разделы покрыты.
- Плейсхолдеры: код-задачи с конкретными интерфейсами; T6 — намеренно runbook (ops, не код).
- Типы/имена: `require_user`, `sign_session/load_session`, cookie `forge_session`, `/auth/login|logout|me` — согласованы между T1/T2/T3.
- Порядок: T1→T2→T3→T4→T5 (код, SDD) → T6 (ops с пользователем).
