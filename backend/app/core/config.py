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