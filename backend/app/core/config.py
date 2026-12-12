from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Request
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    demo_mode: bool = True
    firebase_auth_enabled: bool = Field(
        default=False,
        validation_alias="RULETRACE_FIREBASE_AUTH_ENABLED",
    )
    firebase_project_id: str | None = Field(
        default=None,
        validation_alias="FIREBASE_PROJECT_ID",
    )
    firebase_service_account_path: Path | None = Field(
        default=None,
        validation_alias="FIREBASE_SERVICE_ACCOUNT_PATH",
    )
    rate_limit_enabled: bool = Field(default=True, validation_alias="RULETRACE_RATE_LIMIT_ENABLED")
    rate_limit_ip_per_minute: int = Field(
        default=300, ge=1, le=100000, validation_alias="RULETRACE_RATE_LIMIT_IP_PER_MINUTE"
    )
    rate_limit_subject_per_minute: int = Field(
        default=120, ge=1, le=100000, validation_alias="RULETRACE_RATE_LIMIT_SUBJECT_PER_MINUTE"
    )
    security_hash_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="RULETRACE_SECURITY_HASH_KEY"
    )
    policy_lifecycle_privileged_enabled: bool = False
    policy_emergency_operations_enabled: bool = False
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://ruletrace_app:CHANGE_ME@127.0.0.1:5432/ruletrace"
    )
    dev_workspace_id: str = Field(
        default="11111111-1111-4111-8111-111111111111",
        validation_alias="RULETRACE_DEV_WORKSPACE_ID",
    )
    dev_subject: str = Field(
        default="local-development-admin",
        validation_alias="RULETRACE_DEV_SUBJECT",
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )
    upload_dir: Path = PROJECT_ROOT / "data" / "uploads"
    max_upload_size_mb: int = Field(default=15, ge=1, le=100)
    max_files_per_case: int = Field(default=20, ge=1, le=100)
    max_case_storage_mb: int = Field(default=100, ge=1, le=1024)
    document_processing_max_attempts: int = Field(default=3, ge=1, le=10)
    document_processing_lease_seconds: int = Field(default=900, ge=60, le=7200)
    document_processing_retry_base_seconds: int = Field(default=30, ge=1, le=3600)
    document_processing_poll_seconds: float = Field(default=2.0, gt=0, le=300)
    document_processing_max_pages: int = Field(default=100, ge=1, le=1000)
    document_processing_max_characters: int = Field(default=1_000_000, ge=1000, le=10_000_000)
    document_processing_max_image_pixels: int = Field(default=20_000_000, ge=100_000, le=100_000_000)
    document_processing_max_spreadsheet_rows: int = Field(default=10_000, ge=1, le=100_000)
    document_processing_max_spreadsheet_columns: int = Field(default=128, ge=1, le=2048)
    document_processing_ocr_render_dpi: int = Field(default=180, ge=72, le=300)
    document_processing_ocr_min_characters: int = Field(default=30, ge=1, le=1000)
    document_processing_ocr_min_words: int = Field(default=4, ge=1, le=100)
    document_processing_ocr_meaningful_ratio: float = Field(default=0.6, ge=0, le=1)
    document_processing_ocr_image_coverage_ratio: float = Field(default=0.65, ge=0, le=1)
    log_level: str = "INFO"

    @field_validator("cors_origins", "allowed_hosts", mode="before")
    @classmethod
    def parse_csv_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("upload_dir")
    @classmethod
    def normalize_upload_dir(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @model_validator(mode="after")
    def validate_runtime_mode(self) -> "Settings":
        if len(self.security_hash_key.get_secret_value()) < 32:
            raise ValueError("RULETRACE_SECURITY_HASH_KEY must contain at least 32 characters.")
        if self.app_env == "production":
            raise ValueError(
                "Production startup is disabled until a real authentication provider, "
                "HTTPS deployment, secret provider, malware scanner, and production storage are configured."
            )
        if self.demo_mode and self.app_env != "development":
            raise ValueError("DEMO_MODE is permitted only with APP_ENV=development.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_request_settings(request: Request) -> Settings:
    return request.app.state.settings
