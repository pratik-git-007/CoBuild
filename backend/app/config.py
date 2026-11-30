"""Application configuration (env-driven, see .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Teammate Finder Platform"
    database_url: str = "sqlite:///./teammate_finder.db"

    secret_key: str = "dev-secret-change-me-0123456789abcdef"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days
    college_email_domain: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "noreply@teammatefinder.local"

    # Matching weights (section 7.1)
    w_skill: float = 0.50
    w_availability: float = 0.20
    w_interest: float = 0.15
    w_learning: float = 0.05
    w_reputation: float = 0.10

    # Platform limits
    max_active_projects: int = 5
    super_interest_per_week: int = 3
    match_inactivity_expire_hours: int = 168
    suggestion_notifications_per_day: int = 1
    suggestion_batch_size: int = 10  # FR-5.12

    # Rate limits (NFR-8): max requests per window
    rate_limit_auth: int = 20      # per 15 min
    rate_limit_swipe: int = 120    # per hour
    rate_limit_message: int = 300  # per hour


@lru_cache
def get_settings() -> Settings:
    return Settings()
