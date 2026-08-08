# Forge, срез 7: Деплой + авторизация (Фаза A) — дизайн

Дата: 2026-08-08. Статус: согласовано в брейншторме.
База: срезы 1–6 в main. Ветка: `slice-7` от `main`.

## 1. Цель

Сделать Forge доступным **с телефона откуда угодно, всегда онлайн, за $0/мес и
приватно**. Это Фаза A большой цели «работает на телефоне + автоматизировано
+ минимум внимания». Фаза B (автоматизация/шедулер) и Фаза C (интеграции
ввода: monobank, Telegram) — отдельные срезы.

Решения из брейншторма:
- Доступ — **публичный домен + авторизация** (не туннель).
- Без пассивных расходов → бесплатный стек: **Oracle Cloud Always Free VM** +
  **DuckDNS** (бесплатный сабдомен) + **Caddy** (авто-HTTPS Let's Encrypt).
- Авторизация — **один пользователь**, логин в приложении (пароль хешем).
- Данные — **перенести** с dev (`pg_dump` → restore).
- Выкатка — простой **deploy-скрипт** (ssh → git pull → docker compose up);
  GitHub Actions позже.

## 2. Объём

### Входит (это срез 7)
**Код (делаем через субагентов, TDD+ревью):**
1. Авторизация в API: логин один пользователь, пароль argon2/bcrypt-хешем,
   сессия в httpOnly-cookie, middleware/dependency защищает все data-роуты, logout.
2. Фронт: страница логина, guard роутов (редирект на логин при 401), кнопка выхода.
3. Продакшн-обвязка: `docker-compose.prod.yml` (api uvicorn + db postgres +
   caddy), `Caddyfile` (HTTPS через DuckDNS-домен, статика фронта, реверс-прокси
   `/api`), продакшн-сборка фронта (`vite build` → статические файлы, которые
   отдаёт Caddy).
4. Конфиг/секреты: `.env` на сервере (DB, FINNHUB_API_KEY, APP_USER,
   APP_PASSWORD_HASH, DOMAIN); CORS/куки под домен.
5. Deploy-скрипт (`scripts/deploy.sh`).
6. PWA: проверить установку с телефона по HTTPS (манифест уже есть; иконки/старт).

**Ops-runbook (делаешь ты по шагам, я даю точные команды):**
7. Создать Oracle Free VM (Ubuntu, ARM), открыть порты 80/443, поставить Docker.
8. DuckDNS: сабдомен + токен, указать на IP VM.
9. Клон репо, `.env`, запуск, перенос данных (`pg_dump` dev → restore на сервере).

### Не входит (отдельные срезы / YAGNI)
- Фаза B: шедулер авто-обновления цен, авто-снимки.
- Фаза C: monobank API, Telegram-бот.
- Мульти-пользовательская система, регистрация, сброс пароля по email.
- GitHub Actions CI-деплой (позже).
- Оффлайн-режим PWA (service worker с кэшем) — за рамками; сейчас только
  установка/иконки.

## 3. Архитектура (прод)

```
телефон/браузер ──HTTPS──> [Oracle VM: Caddy :443]
                                 ├── /            → статика фронта (vite build)
                                 └── /api/*       → reverse_proxy → api:8000 (uvicorn)
                                                        └── db:5432 (postgres, volume)
Caddy: авто-TLS Let's Encrypt для <sub>.duckdns.org; security-заголовки.
```
- Дев-режим (`docker-compose.yml`, Vite dev :5173) не трогаем — остаётся для локалки.
- Прод — отдельный `docker-compose.prod.yml`: фронт собирается в статику и
  отдаётся Caddy (без Node-контейнера в проде); api и db как есть.

## 4. Авторизация (детали)

- **Один пользователь.** Учётка из env: `APP_USER` (имя/email) + `APP_PASSWORD_HASH`
  (argon2-хеш через passlib+argon2-cffi; генерируем хелпером `python -m app.auth hash <pwd>`).
  Пароль в открытом виде нигде не хранится/не коммитится.
- `POST /auth/login` {user, password} → сверка хеша (`passlib`); успех →
  ставит httpOnly+Secure+SameSite=Lax cookie с подписанной сессией (itsdangerous
  или JWT `python-jose`); неуспех → 401. Простая защита от перебора: небольшая
  задержка/счётчик на неуспех.
- `POST /auth/logout` → чистит cookie. `GET /auth/me` → 200 если залогинен, иначе 401.
- **Dependency `require_user`** вешается на ВСЕ data-роуты (accounts, transactions,
  pockets, debts, categories, imports, summary, investments, series). `/health` и
  `/auth/login` — открытые.
- Фронт: `LoginPage`; `AuthGuard` вокруг роутов — при 401 от API редирект на
  `/login`; кнопка «Выйти» (в сайдбаре/настройках). Токен/сессия — в cookie
  (фронт не хранит пароль).

## 5. Продакшн-сборка и Caddy

- `web/Dockerfile` (или отдельный build-stage): `npm ci && npm run build` → `/dist`.
  Прод не запускает `vite dev`. Статику монтируем/копируем в Caddy.
- `Caddyfile`:
  ```
  {$DOMAIN} {
      encode gzip
      handle /api/* { reverse_proxy api:8000 }
      handle { root * /srv/web/dist; try_files {path} /index.html; file_server }
      header { ... security headers ... }
  }
  ```
- `API_URL`/BASE фронта в проде — относительный `/api` (уже так в `api/client.ts`:
  `BASE="/api"`), так что фронт и API за одним доменом — CORS не нужен вообще
  (same-origin). Дев-CORS оставляем.

## 6. Данные

- Перенос: на dev `pg_dump` → файл; на сервере `psql`/`pg_restore` в свежий
  Postgres-том. Runbook даст точные команды. Реальная выписка — только данные
  пользователя, живёт на его приватном сервере (ок).
- Alembic: на сервере `alembic upgrade head` (схема 0001..0006).

## 7. Деплой

- `scripts/deploy.sh`: `git pull && docker compose -f docker-compose.prod.yml up -d --build && docker compose ... exec api alembic upgrade head`.
- Обновление = ssh на VM + `./scripts/deploy.sh`.

## 8. Безопасность
- Только HTTPS (Caddy редиректит 80→443). Auth на всех data-роутах. Секреты в
  gitignored `.env`. Cookie httpOnly+Secure+SameSite. Базовая анти-brute-force
  задержка на логине. Caddy security-заголовки (HSTS, X-Content-Type-Options,
  Referrer-Policy). Firewall Oracle: только 22/80/443.

## 9. Тестирование
- Backend: `/auth/login` (успех ставит cookie, неуспех 401), `require_user`
  (data-роут без сессии → 401, с сессией → 200), `/auth/logout`, генерация/сверка
  хеша. Существующие тесты: обновить фикстуру `client`, чтобы ходила
  авторизованной (иначе все 401) — добавить в conftest логин/подстановку сессии.
- Frontend: guard-редирект при 401; форма логина (юнит на сабмит/ошибку).
- Прод-обвязка (compose/Caddy/деплой) — не юнит-тестами, а smoke по runbook
  (после деплоя: открыть домен с телефона, залогиниться, увидеть данные, PWA-установка).

## 10. Фазы реализации (порядок)
1. Backend-auth (эндпоинты + `require_user` + хеш-хелпер) + обновить conftest/тесты.
2. Навесить `require_user` на все data-роуты.
3. Frontend: LoginPage + AuthGuard + logout.
4. Прод-обвязка: `docker-compose.prod.yml` + `Caddyfile` + прод-сборка фронта + `deploy.sh`.
5. PWA-проверка (манифест/иконки по HTTPS).
6. Ops-runbook (Oracle VM + DuckDNS + деплой + перенос данных) — с тобой, по шагам.

## 11. Принятые решения (ревью)
1. Сессия — **подписанный httpOnly+Secure+SameSite=Lax cookie** (itsdangerous), не JWT.
2. Хеш пароля — **argon2** (`argon2-cffi` через passlib).
3. Имя DuckDNS-сабдомена и логин задаются на этапе ops (в `.env`), в коде не хардкодятся.
