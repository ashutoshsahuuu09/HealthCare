"""Core configuration.

Every secret and tunable is read from the environment (optionally via a local
`.env` file) through pydantic-settings - no credentials are hard coded.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three levels up
BASE_DIR = Path(__file__).resolve().parents[3]

_DEV_JWT_SECRET = "dev-only-secret-change-me"


class Settings(BaseSettings):
    """Runtime settings sourced from environment variables / `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---------- runtime ----------
    app_name: str = "Health Screening API"
    app_version: str = "0.1.0"
    environment: str = Field(default="development")
    api_prefix: str = "/api/v1"

    # ---------- mongodb ----------
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db_name: str = "health_screening"
    mongo_server_selection_timeout_ms: int = 5000
    validation_schema_dir: Path | None = None

    # ---------- auth (phase 2) ----------
    jwt_secret: str = _DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    # bcrypt work factor: 12 in production (~0.4 s/hash), lowered by the test
    # suite via BCRYPT_ROUNDS to keep pytest fast.
    bcrypt_rounds: int = Field(default=12, ge=4, le=15)

    # ---------- http ----------
    cors_origins: str = "http://localhost:5173"

    # ---------- upload limits ----------
    max_image_mb: int = 5
    max_ecg_mb: int = 20

    # ---------- derived ----------

    @field_validator("environment")
    @classmethod
    def _normalise_environment(cls, value: str) -> str:
        return value.strip().lower()

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_image_bytes(self) -> int:
        return self.max_image_mb * 1024 * 1024

    @property
    def max_ecg_bytes(self) -> int:
        return self.max_ecg_mb * 1024 * 1024

    @property
    def resolved_validation_dir(self) -> Path:
        """Directory holding the `$jsonSchema` files for each collection."""
        if self.validation_schema_dir is not None:
            return Path(self.validation_schema_dir)
        return BASE_DIR / "mongo-init" / "validation"

    def validate_runtime_secrets(self) -> None:
        """Fail fast when production starts with placeholder secrets."""
        if not self.is_production:
            return
        problems: list[str] = []
        if self.jwt_secret == _DEV_JWT_SECRET or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET is missing or still the development placeholder")
        if "change-me" in self.mongo_uri:
            problems.append("MONGO_URI still contains the placeholder password")
        if problems:
            raise RuntimeError(
                "Refusing to start in production with unsafe configuration: "
                + "; ".join(problems)
            )


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor (tests call `get_settings.cache_clear()`)."""
    return Settings()


# Module-level singleton used across the application.
settings = get_settings()
