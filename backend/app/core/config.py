"""Application settings loaded from environment variables.

Secrets are never hardcoded. In non-production environments a random
development key is generated when SECRET_KEY is absent, which keeps the
app runnable out of the box without shipping a static secret.
"""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- application ---
    app_name: str = "ForgeLab Couple & Family Monitoring System"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = True
    api_prefix: str = "/api/v1"
    cors_origins: str = "*"

    # --- security ---
    secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    expose_dev_tokens: bool = True
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 300
    login_rate_limit_per_minute: int = 20

    # --- database ---
    database_url: str = f"sqlite:///{BACKEND_DIR / 'forgelab.db'}"
    auto_create_tables: bool = True
    seed_defaults: bool = True

    # --- storage ---
    storage_dir: str = str(BACKEND_DIR / "storage")
    max_upload_mb: int = 12
    free_photo_limit: int = 25
    vip_photo_limit: int = 2000
    free_storage_mb: int = 200
    vip_storage_mb: int = 10240
    free_history_days: int = 7
    vip_history_days: int = 365
    max_family_groups_free: int = 1
    max_family_groups_vip: int = 5

    # --- bootstrap admin (one-time, from environment) ---
    admin_email: str = ""
    admin_password: str = ""
    admin_username: str = "forgelab_admin"

    # --- payments ---
    payment_instructions: str = (
        "Transfer the exact amount to the ForgeLab account and submit the "
        "transaction reference together with a receipt screenshot. VIP is activated "
        "manually by an administrator after verification."
    )
    payment_currency: str = "MMK"

    # --- firebase cloud messaging (optional) ---
    fcm_project_id: str = ""
    fcm_service_account_json: str = ""

    @field_validator("secret_key")
    @classmethod
    def _ensure_secret(cls, value: str) -> str:
        if value:
            return value
        return ""

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @property
    def allowed_origins(self) -> List[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def upload_path(self) -> Path:
        path = Path(self.storage_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.secret_key:
        if settings.is_production:
            raise RuntimeError(
                "SECRET_KEY must be set in production. Copy .env.example to .env "
                "and provide a unique value (python -c \"import secrets;print(secrets.token_urlsafe(64))\")."
            )
        settings.secret_key = secrets.token_urlsafe(64)
    return settings
