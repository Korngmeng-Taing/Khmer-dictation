"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Configuration settings for the KhmerDictation backend."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="KhmerDictation", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    postgres_user: str = Field(default="khmerdictation", alias="POSTGRES_USER")
    postgres_password: str = Field(default="", alias="POSTGRES_PASSWORD")
    postgres_db: str = Field(default="khmerdictation", alias="POSTGRES_DB")
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    database_url: str | None = Field(default=None, alias="DATABASE_URL")

    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )
    audio_dir: str = Field(default="./audio/generated", alias="AUDIO_DIR")
    models_dir: str = Field(default="./models", alias="MODELS_DIR")
    default_tts_model: str = Field(default="openbmb/VoxCPM2", alias="TTS_MODEL_ID")
    ocr_warmup_enabled: bool = Field(default=False, alias="OCR_WARMUP_ENABLED")
    session_retention_days: int = Field(default=180, alias="SESSION_RETENTION_DAYS", ge=1)
    admin_api_key: str = Field(default="", alias="ADMIN_API_KEY")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    minio_endpoint: str = Field(default="", alias="MINIO_ENDPOINT")
    minio_access_key: str = Field(default="", alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="", alias="MINIO_SECRET_KEY")
    minio_audio_bucket: str = Field(default="khmer-audio", alias="MINIO_AUDIO_BUCKET")
    minio_secure: bool = Field(default=False, alias="MINIO_SECURE")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def minio_enabled(self) -> bool:
        return bool(self.minio_endpoint and self.minio_access_key and self.minio_secret_key)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sqlalchemy_database_uri(self) -> str:
        """Return explicit DATABASE_URL or build one from PostgreSQL fields."""
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origins(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip()
            for origin in self.cors_origins_raw.split(",")
            if origin.strip()
        ]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def resolved_audio_dir(self) -> Path:
        """Resolve AUDIO_DIR reliably across Docker (/app) and local Windows runs."""
        raw = Path(self.audio_dir)
        if raw.is_absolute():
            return raw
        project_candidate = (PROJECT_ROOT / raw).resolve()
        if project_candidate.exists():
            return project_candidate
        return raw.resolve()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def resolved_models_dir(self) -> Path:
        """Resolve MODELS_DIR reliably across Docker (/app/models) and local runs."""
        raw = Path(self.models_dir)
        if raw.is_absolute():
            return raw
        project_candidate = (PROJECT_ROOT / raw).resolve()
        if project_candidate.exists():
            return project_candidate
        return raw.resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
