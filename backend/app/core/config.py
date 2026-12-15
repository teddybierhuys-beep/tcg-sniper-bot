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
    # Scanner politeness settings
    scanner_user_agent: str = "PokemonSniper/0.3 (personal price monitor; respects robots.txt)"
    scanner_timeout_seconds: float = 15.0
    scanner_retries: int = 2
    scanner_backoff_seconds: float = 5.0
    scanner_min_host_interval_seconds: float = 10.0
    scanner_min_interval_minutes: int = 5
    # eBay Browse API (optional; asking prices only)
    ebay_client_id: str = ""
    ebay_client_secret: str = ""
    ebay_marketplace: str = "EBAY_DE"
    # Telegram bot (optional). Create a bot with @BotFather and put its token here.
    telegram_bot_token: str = ""
    telegram_api_base: str = "https://api.telegram.org"
    # AI Analyst (optional)
    anthropic_api_key: str = ""
    analyst_model: str = "claude-opus-5-5"


@lru_cache
def get_settings() -> Settings:
    return Settings()
