from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-transcribe"
    gemini_timeout_s: int = Field(default=900, ge=60, le=3600)
    gemini_concurrency: int = Field(default=2, ge=1, le=8)
    api_keys: str = ""
    tenants_file: Path | None = None
    internal_key: str = ""
    public_files_url: str = ""
    data_dir: Path = ROOT_DIR / "data"
    max_upload_bytes: int = Field(default=1_073_741_824, ge=1_048_576, le=4_294_967_296)
    max_audio_seconds: int = Field(default=18_000, ge=60, le=36_000)
    chunk_seconds: int = Field(default=3000, ge=300, le=3480)
    max_jobs: int = Field(default=4, ge=1, le=32)
    transcript_ttl_hours: int = Field(default=24, ge=1, le=720)
    language_codes: str = ""
    log_format: Literal["text", "json"] = "text"

    @field_validator("log_format", mode="before")
    @classmethod
    def blank_means_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower() or "text"
        return value

    @field_validator("tenants_file", mode="before")
    @classmethod
    def blank_means_unset(cls, value: object) -> object:
        # Compose and the test suite blank a path from .env this way; env_ignore_empty would fall
        # back to the line in .env instead.
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("tenants_file", "data_dir")
    @classmethod
    def anchor_path(cls, value: Path | None) -> Path | None:
        if value is None:
            return None
        value = value.expanduser()
        return value if value.is_absolute() else ROOT_DIR / value

    @property
    def api_key_list(self) -> list[str]:
        return [key.strip() for key in self.api_keys.split(",") if key.strip()]

    @property
    def default_language_codes(self) -> tuple[str, ...]:
        return tuple(code.strip() for code in self.language_codes.split(",") if code.strip())


settings = Settings()
