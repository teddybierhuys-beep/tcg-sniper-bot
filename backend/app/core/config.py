"""Application settings, read from environment variables or backend/.env."""
from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LootTracker"
    environment: str = "development"   # "production" switches on the strict start-up checks
    database_url: str = "sqlite:///./pokemon_sniper.db"
    secret_key: str = "change-me"
    session_hours: int = 72
    cookie_secure: bool = False
    frontend_origin: str = "http://localhost:3000"
    log_level: str = "INFO"
    session_cookie_name: str = "ps_session"
    login_rate_limit: str = "5/minute"
    # Header with the visitor's real IP address, set by the proxy in front of the app (Cloudflare on
    # Render). Only trust a header that the proxy always overwrites. Empty = the connection's address.
    client_ip_header: str = "True-Client-IP"
    # After this many wrong passwords or codes in a row an account is locked for a while, also
    # when the attempts come from many different addresses.
    login_max_failures: int = 10
    login_lock_minutes: int = 15
    # Hours a one-time "choose your password" link stays valid.
    login_link_hours: int = 72
    # Forgotten owner password: set OWNER_RESET_CODE (at least 16 characters) in the hosting dashboard,
    # then use "Wachtwoord vergeten?" on the login page. Remove it again afterwards.
    owner_reset_code: str = ""
    default_rate_limit: str = "300/minute"
    scheduler_enabled: bool = True
    # Scanner politeness settings
    scanner_user_agent: str = "LootTracker/1.0 (price monitor; respects robots.txt)"
    scanner_timeout_seconds: float = 15.0
    scanner_retries: int = 2
    scanner_backoff_seconds: float = 5.0
    scanner_min_host_interval_seconds: float = 10.0
    scanner_min_interval_minutes: int = 5
    # Pages read at one shop before the next shop gets its turn (30 pages = 5 minutes).
    scanner_pages_per_turn: int = 30
    # Release boost: around a set's release, watched products are checked more often (still one
    # request per host every scanner_min_host_interval_seconds, still obeying robots.txt).
    scanner_release_interval_minutes: int = 2
    release_boost_days_before: int = 1
    release_boost_days_after: int = 3
    # New product pages from a shop's public sitemap
    discovery_interval_minutes: int = 30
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

    # --- Selling the app to other businesses ---
    # Anyone may create their own business account on /aanmelden. Off by default: switch on when
    # the terms, privacy statement and prices are final.
    signup_enabled: bool = False
    trial_days: int = 14
    # Launch offer ("founders"): the first N businesses that sign up get a longer free period and a
    # discount (founder_discount_pct) on every payment for as long as they stay subscribed.
    launch_offer_count: int = 100
    launch_offer_days: int = 90
    founder_discount_pct: int = 20
    # Waiting list: every `referral_bonus_every` people someone brings in = `referral_bonus_days` extra
    # free days when they create their account, at most `referral_bonus_max_days`. Each referral also
    # moves them `referral_position_boost` places up the list.
    referral_bonus_every: int = 3
    referral_bonus_days: int = 30
    referral_bonus_max_days: int = 90
    referral_position_boost: int = 10
    # Subscriptions through Mollie (https://www.mollie.com). Without a key, billing is off and
    # every business can use everything (handy while testing with friends).
    mollie_api_key: str = ""
    mollie_api_base: str = "https://api.mollie.com/v2"
    # Monthly prices per currency (EUR and GBP include VAT, USD excludes sales tax).
    # A year costs `yearly_months_paid` months. "pro" is the plan customers know as Plus.
    price_basic_cents: int = 1500
    price_pro_cents: int = 3000
    price_max_cents: int = 5000
    price_basic_gbp_cents: int = 1300
    price_pro_gbp_cents: int = 2600
    price_max_gbp_cents: int = 4300
    price_basic_usd_cents: int = 1600
    price_pro_usd_cents: int = 3200
    price_max_usd_cents: int = 5300
    yearly_months_paid: int = 10
    # AI Analyst questions per month per plan (-1 = unlimited). The platform workspace is unlimited.
    ai_limit_trial: int = 10
    ai_limit_basic: int = 0
    ai_limit_pro: int = 100
    ai_limit_max: int = 100
    # E-mail (password reset) through Resend (https://resend.com). Without a key, no e-mails are sent.
    resend_api_key: str = ""
    mail_from: str = ""            # e.g. "LootTracker <noreply@loottracker.nl>"
    # How long personal data is kept (also stated in app/legal/privacy.md): waiting-list entries after
    # joining, and a business's data after its trial or subscription ended.
    waitlist_retention_days: int = 365
    inactive_retention_days: int = 365
    support_email: str = ""        # shown to customers as contact address
    # Who offers the app: filled in on the terms, privacy statement and data processing agreement.
    legal_name: str = ""           # official (trade) name as registered with the KvK
    legal_kvk: str = ""            # KvK number
    legal_address: str = ""        # street, number, postal code and town
    legal_city: str = ""           # town whose court handles disputes, e.g. "Utrecht"

    # Render sets this automatically to the service's public https:// address.
    render_external_url: str = ""
    # Other web addresses the app is reachable on (own domain), comma separated,
    # e.g. "https://loottracker.nl,https://www.loottracker.nl". Logins from these are allowed.
    extra_origins: str = ""

    @property
    def allowed_origins(self) -> list[str]:
        """Every address the website is served on: main address, Render address and extras."""
        found = [self.frontend_origin, self.render_external_url, *self.extra_origins.split(",")]
        result: list[str] = []
        for origin in found:
            origin = origin.strip().rstrip("/")
            if origin and origin not in result:
                result.append(origin)
        return result

    @model_validator(mode="after")
    def _default_origin_on_render(self):
        """Single-service hosting: the app's own public address is the frontend origin."""
        if "frontend_origin" not in self.model_fields_set and self.render_external_url:
            self.frontend_origin = self.render_external_url.rstrip("/")
        return self

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Hosting providers hand out postgres:// or postgresql:// URLs; use the psycopg 3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v


def production_problems(cfg: "Settings") -> list[str]:
    """Settings that are unsafe when the app is reachable from the internet."""
    problems = []
    if not cfg.cookie_secure:
        problems.append("COOKIE_SECURE must be true (the app must be served over HTTPS)")
    if cfg.secret_key in ("", "change-me") or len(cfg.secret_key) < 32:
        problems.append("SECRET_KEY must be a long random value (at least 32 characters)")
    if not cfg.frontend_origin.startswith("https://"):
        problems.append("FRONTEND_ORIGIN must be the https:// address of the frontend")
    if cfg.database_url.startswith("sqlite"):
        problems.append("DATABASE_URL should point to PostgreSQL in production")
    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
