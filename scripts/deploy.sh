#!/usr/bin/env bash
# Прод-деплой Forge: git pull -> сборка фронта -> поднять стек -> миграции.
# Запускать на сервере из корня репозитория: ./scripts/deploy.sh
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

git pull

docker compose -f docker-compose.prod.yml --profile build run --rm webbuild

docker compose -f docker-compose.prod.yml up -d --build

docker compose -f docker-compose.prod.yml exec -T api uv run alembic upgrade head

echo "Деплой завершён."
