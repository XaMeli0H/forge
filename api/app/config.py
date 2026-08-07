from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://finance:finance@localhost:5433/finance"
    cors_origins: list[str] = ["http://localhost:5173"]
    finnhub_api_key: str = ""


settings = Settings()
