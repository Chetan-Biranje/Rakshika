"""Validated application configuration."""
from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Universal-OS"
    app_env: str = "development"
    app_version: str = "0.2.0"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./universal_os.db"
    jwt_secret_key: str = "development-only-change-this-secret-before-deploying"
    data_encryption_key: str = ""
    previous_data_encryption_key: str = ""
    jwt_issuer: str = "universal-os"
    jwt_audience: str = "universal-os-api"
    access_token_minutes: int = Field(default=15, ge=5, le=60)
    refresh_session_days: int = Field(default=7, ge=1, le=30)
    auth_rate_limit_enabled: bool = True
    auth_rate_limit_max_attempts: int = Field(default=15, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    allow_public_signup: bool = True
    storage_local_dir: str = "./data/documents"
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.app_env.lower() == "production":
            if len(self.jwt_secret_key) < 32 or self.jwt_secret_key.lower().startswith(("development-only", "replace_", "change-me", "changeme")):
                raise ValueError("Production requires a strong JWT_SECRET_KEY of at least 32 characters.")
            if self.data_encryption_key and (len(self.data_encryption_key) < 32 or self.data_encryption_key.lower().startswith(("development-only", "replace_", "change-me", "changeme"))):
                raise ValueError("DATA_ENCRYPTION_KEY must be at least 32 characters when configured in production.")
            if not self.database_url.startswith("postgresql"):
                raise ValueError("Production requires a PostgreSQL DATABASE_URL.")
        return self

@lru_cache
def get_settings() -> Settings:
    return Settings()
