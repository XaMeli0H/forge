from typing import Protocol

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://finance:finance@localhost:5433/finance"
    cors_origins: list[str] = ["http://localhost:5173"]
    finnhub_api_key: str = ""
    app_user: str = "admin"
    app_password_hash: str = ""
    session_secret: str = "dev-insecure-change-me"
    cookie_secure: bool = True
    # Вложения карточек. Каталог монтируется отдельным docker-томом; бэкап
    # тома описан в README рядом с бэкапом Postgres — том, который никто не
    # бэкапит, это не хранилище, а потерянные файлы.
    attachments_dir: str = "./data/attachments"
    attachment_max_bytes: int = 25 * 1024 * 1024


settings = Settings()


class _ProdConfigLike(Protocol):
    cookie_secure: bool
    session_secret: str
    app_password_hash: str


def verify_prod_config(settings: _ProdConfigLike) -> None:
    """Fail-fast, если прод (cookie_secure=True) стартует с небезопасным конфигом.

    Иначе поддельная/дефолтная подпись cookie или пустой пароль дают доступ
    без реального логина. Чистая функция — вызывается из lifespan в main.py,
    НЕ на уровне импорта модуля, чтобы не ломать тесты (ASGITransport без
    lifespan) и не мешать `python -m app.auth hash ...` и т.п.
    """
    if settings.cookie_secure and (
        not settings.session_secret or settings.session_secret == "dev-insecure-change-me"
    ):
        raise RuntimeError("В проде SESSION_SECRET должен быть задан (COOKIE_SECURE=true)")
    if settings.cookie_secure and not settings.app_password_hash:
        raise RuntimeError("В проде APP_PASSWORD_HASH должен быть задан")
