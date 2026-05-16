"""Application configuration loaded from env."""
from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_name: str = "TDS Reconciliation Platform"
    environment: str = "development"
    debug: bool = True

    # Database
    database_url: str = "postgresql+psycopg2://tds:tds@localhost:5432/tds_recon"

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        # Render/Heroku style postgres:// → SQLAlchemy needs postgresql+psycopg2://
        if v.startswith("postgres://"):
            v = v.replace("postgres://", "postgresql+psycopg2://", 1)
        elif v.startswith("postgresql://") and "+psycopg2" not in v:
            v = v.replace("postgresql://", "postgresql+psycopg2://", 1)
        return v

    # Redis / Celery (optional — Phase 1 demo does not require it)
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    secret_key: str = "change-me-in-production-min-32-chars-long"
    access_token_expire_minutes: int = 60 * 8        # 8 hours
    refresh_token_expire_days: int = 14
    jwt_algorithm: str = "HS256"

    # File uploads
    upload_dir: str = "/tmp/tds_uploads"
    max_upload_mb: int = 50

    # Indian FY
    current_fy: str = "2025-26"


@lru_cache
def get_settings() -> Settings:
    return Settings()
