from dataclasses import dataclass

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


class MigrationTargetError(ValueError):
    """Raised when a configured URL is not the approved local migration target."""


@dataclass(frozen=True)
class MigrationTarget:
    driver: str
    host: str
    port: int
    database: str
    username: str


def validate_migration_target(database_url: str | URL) -> MigrationTarget:
    try:
        url = make_url(database_url)
        port = url.port
    except (ArgumentError, TypeError, ValueError):
        raise MigrationTargetError("DATABASE_URL is malformed.") from None

    driver = url.drivername
    host = url.host
    database = url.database
    username = url.username

    if driver != "postgresql+psycopg":
        raise MigrationTargetError(
            "DATABASE_URL must use the postgresql+psycopg driver."
        )
    if host != "127.0.0.1":
        raise MigrationTargetError("DATABASE_URL host must be 127.0.0.1.")
    if port != 5432:
        raise MigrationTargetError("DATABASE_URL port must be 5432.")
    if database != "ruletrace":
        raise MigrationTargetError("DATABASE_URL database must be ruletrace.")
    if username != "ruletrace_app":
        raise MigrationTargetError("DATABASE_URL username must be ruletrace_app.")

    password = url.password
    if password is None or not password.strip() or password.strip() == "CHANGE_ME":
        raise MigrationTargetError(
            "DATABASE_URL must contain a non-empty password other than CHANGE_ME."
        )
    if url.query:
        raise MigrationTargetError("DATABASE_URL query parameters are not supported.")

    return MigrationTarget(
        driver=driver,
        host=host,
        port=port,
        database=database,
        username=username,
    )
