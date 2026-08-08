from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://finance:finance@localhost:5433/finance"
    cors_origins: list[str] = ["http://localhost:5173"]
    finnhub_api_key: str = ""
    app_user: str = "admin"
    app_password_hash: str = ""
    session_secret: str = "dev-insecure-change-me"
    cookie_secure: bool = True


settings = Settings()
