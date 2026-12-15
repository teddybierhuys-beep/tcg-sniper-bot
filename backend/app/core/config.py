"""Application settings, read from environment variables or backend/.env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Pokémon Sniper"
    database_url: str = "sqlite:///./pokemon_sniper.db"
    secret_key: str = "change-me"
    session_hours: int = 72
    cookie_secure: bool = False
    frontend_origin: str = "http://localhost:3000"
    log_level: str = "INFO"
    session_cookie_name: str = "ps_session"
    login_rate_limit: str = "5/minute"
    default_rate_limit: str = "300/minute"
    scheduler_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
