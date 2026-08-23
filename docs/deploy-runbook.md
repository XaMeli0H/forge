# Forge — деплой на Oracle Cloud Free (Фаза A, срез 7)

Развёртывание Forge на бесплатной всегда-онлайн VM с публичным HTTPS и логином.
Стек: **Oracle Cloud Always Free VM + DuckDNS + Caddy(авто-HTTPS) + Docker Compose (prod)**.
Стоимость: **$0/мес**. Делается один раз; дальше обновление — `./scripts/deploy.sh`.

> Обозначения: `<...>` — подставь своё. Команды с `#` — на VM (ssh), с `$` — локально (Mac).

## 0. Что понадобится
- Аккаунт Oracle Cloud (для верификации нужна карта — **не списывают**).
- Аккаунт DuckDNS (вход через GitHub/Google) — бесплатный сабдомен.
- SSH-ключ (`~/.ssh/id_ed25519.pub`; если нет — `$ ssh-keygen -t ed25519`).

## 1. Создать VM (Oracle Console)
1. Compute → Instances → **Create instance**.
2. Image: **Ubuntu 22.04**. Shape: **Ampere (Arm) — VM.Standard.A1.Flex**, отметка **Always Free eligible** (1-2 OCPU, 6-12 ГБ RAM — щедро).
3. Add SSH key → вставь содержимое `~/.ssh/id_ed25519.pub`.
4. Создай. Запиши **публичный IP**.
5. **Открыть порты:** Networking → VCN → Security List → Ingress rules → добавь `0.0.0.0/0` TCP **80** и **443** (22 уже открыт).

## 2. Подготовить VM
```
$ ssh ubuntu@<IP>
# sudo apt update && sudo apt install -y docker.io docker-compose-plugin git
# sudo usermod -aG docker ubuntu && exit      # перелогиниться, чтобы docker без sudo
$ ssh ubuntu@<IP>
# sudo ufw allow 22,80,443/tcp && sudo ufw --force enable
```

## 3. DuckDNS
1. https://www.duckdns.org → войти → создать домен `<sub>` → домен будет `<sub>.duckdns.org`.
2. В поле current ip укажи `<IP>` VM (или кнопкой). Запиши **token**.
3. (Опц., если IP VM может меняться) на VM cron обновления:
   `# (crontab -l 2>/dev/null; echo "*/5 * * * * curl -s 'https://www.duckdns.org/update?domains=<sub>&token=<token>&ip=' >/dev/null") | crontab -`

## 4. Код и секреты
```
# git clone <repo-url> forge && cd forge
# git checkout main
# cp .env.example .env
```
Сгенерируй секреты и заполни `.env`:
```
# docker compose -f docker-compose.prod.yml --profile build run --rm webbuild true  # (или позже в deploy)
# cd api && APP_HASH=$(uv run python -m app.auth hash '<твой-пароль>') && cd ..   # если uv есть; иначе в контейнере (см. ниже)
# SESSION=$(openssl rand -hex 32)
```
`.env` (пример):
```
DOMAIN=<sub>.duckdns.org
DATABASE_URL=postgresql+asyncpg://finance:finance@db:5432/finance
FINNHUB_API_KEY=<твой-40-символьный-ключ>
APP_USER=<логин>
APP_PASSWORD_HASH=<хеш из app.auth hash>
SESSION_SECRET=<openssl rand -hex 32>
COOKIE_SECURE=true
```
> Хеш пароля без локального uv — в контейнере после первого билда:
> `# docker compose -f docker-compose.prod.yml run --rm api uv run python -m app.auth hash '<пароль>'`
> ⚠️ `.env` в git НЕ коммитить (уже в .gitignore). Не оставляй `SESSION_SECRET`/`APP_PASSWORD_HASH` пустыми — прод откажется стартовать (fail-fast).

## 5. Запуск
```
# ./scripts/deploy.sh
```
Скрипт: соберёт фронт (webbuild) → поднимет db/api/caddy → применит миграции. Caddy сам получит HTTPS-сертификат Let's Encrypt для `<sub>.duckdns.org` (нужно, чтобы 80/443 были доступны и домен резолвился на IP).
Проверка: `# docker compose -f docker-compose.prod.yml ps` (все healthy), `# curl -I https://<sub>.duckdns.org` (200/301).

## 6. Перенести данные с dev
На Mac (dev-стек не обязателен, нужен только Postgres на :5433 с данными):
```
$ docker compose exec -T db pg_dump -U finance -Fc finance > forge-dev.dump
$ scp forge-dev.dump ubuntu@<IP>:~/forge/
```
На VM:
```
# docker compose -f docker-compose.prod.yml exec -T db pg_restore -U finance -d finance --clean --if-exists < forge-dev.dump
# docker compose -f docker-compose.prod.yml exec -T api uv run alembic upgrade head
```
(Если restore ругается на несуществующие объекты при --clean — это норм для чистой БД.)

Вложения карточек лежат не в базе, а в томе `attachments` — переносить их надо отдельно:
```
$ docker compose cp api:/srv/attachments ./attachments-dev
$ scp -r attachments-dev ubuntu@<IP>:~/forge/
```
На VM:
```
# docker compose -f docker-compose.prod.yml cp ./attachments-dev/. api:/srv/attachments
```

## 6a. Бэкап
Бэкапить надо **и базу, и том вложений** — по отдельности они бесполезны: база
будет ссылаться на пропавшие файлы, файлы окажутся без карточек.
```
# docker compose -f docker-compose.prod.yml exec -T db pg_dump -U finance -Fc finance > forge-$(date +%F).dump
# docker compose -f docker-compose.prod.yml cp api:/srv/attachments ./attachments-$(date +%F)
```

## 7. Смоук с телефона
1. Открой `https://<sub>.duckdns.org` — должна быть страница логина.
2. Войди (APP_USER + пароль). Увидь свои данные.
3. Chrome/Safari → «Добавить на главный экран / Установить приложение» — PWA-иконка.

## Обновления в будущем
```
$ ssh ubuntu@<IP> 'cd forge && ./scripts/deploy.sh'
```

## Траблшутинг
- **HTTPS не поднялся:** проверь, что домен резолвится на IP (`dig <sub>.duckdns.org`), порты 80/443 открыты в Security List И ufw; логи `# docker compose -f docker-compose.prod.yml logs caddy`.
- **502 на /api:** api не поднялся — `# docker compose -f docker-compose.prod.yml logs api` (частая причина — пустой SESSION_SECRET/APP_PASSWORD_HASH → fail-fast RuntimeError).
- **Логин не проходит:** проверь APP_PASSWORD_HASH (сгенерирован тем же `app.auth hash`), COOKIE_SECURE=true и что заходишь по https.
