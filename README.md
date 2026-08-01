# Forge — личная платформа (срез 1: Финансы)

## Запуск

```
docker compose up -d          # db + api + web
cd api && uv run alembic upgrade head && uv run python -m app.seed   # первый раз
open http://localhost:5173
```

API поднимается на `:8000` (через прокси Vite доступен как `/api`), web — на `:5173`,
Postgres — на `:5433` (хост) / `5432` (внутри compose-сети).
`uv run alembic upgrade head` и `uv run python -m app.seed` подключаются к базе
через `DATABASE_URL` (по умолчанию `postgresql+asyncpg://finance:finance@localhost:5433/finance`,
см. `.env.example`) — их можно гонять с хоста, пока `db` поднята в docker compose.
Сид идемпотентен: счета создаются один раз по имени, маппинг категорий (`c24_names`)
обновляется при повторном запуске, но имя/иконка уже существующих категорий не трогаются.
Вариант без хостового Python — выполнить их прямо в контейнере:
`docker compose exec api uv run alembic upgrade head && docker compose exec api uv run python -m app.seed`.

## Тесты

```
cd api && uv run pytest -q
cd web && npx vitest run
```

## iPhone (Tailscale)

1. Tailscale на Mac и iPhone, один аккаунт.
2. На iPhone: `http://<mac-tailscale-name>:5173` → Поделиться → «На экран Домой».
3. Mac не должен спать: Настройки → Battery → Prevent sleeping on power.

## Импорт C24

C24 → Transaktionen → экспорт CSV → страница «Импорт C24».

Формат: экспорт из веб-банкинга `banking.c24.de/transaktionen`, разделитель-запятая
(поддерживается и старый `;`-формат — парсер сам определяет разделитель по заголовку).
Если упало «колонка не найдена» или банк поменял названия/состав колонок —
поправь `ALIASES` в `api/app/c24.py`.

Повторная загрузка того же файла безопасна: дубли определяются по отпечатку строки
и на экране импорта показываются приглушённо, коммит просто пропускает уже
загруженные операции («Импортировано: N, пропущено дублей: M»).
