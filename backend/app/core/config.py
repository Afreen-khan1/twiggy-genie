from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TWIGGY GENIE API"
    environment: str = "development"
    api_prefix: str = "/api"
    database_url: str = "sqlite+aiosqlite:///./twiggy_genie.db"
    frontend_origin: str = "http://localhost:5173"

    session_ttl_hours: int = 24
    order_simulator_mode: str = "on_track"

    mcp_path: str = "/mcp"
    mcp_bearer_required: bool = True

    llm_provider: str = "none"
    llm_model: str = ""
    gemini_api_key: str | None = None
    groq_api_key: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()