from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://finance:finance@localhost:5433/finance"
    cors_origins: list[str] = ["http://localhost:5173"]


settings = Settings()
