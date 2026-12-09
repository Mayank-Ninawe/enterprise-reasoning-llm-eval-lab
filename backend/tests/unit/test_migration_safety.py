from urllib.parse import quote

import pytest

from backend.app.core.migration_safety import (
    MigrationTargetError,
    validate_migration_target,
)


def database_url(
    *,
    driver: str = "postgresql+psycopg",
    username: str = "ruletrace_app",
    password: str = "test-only-password",
    host: str = "127.0.0.1",
    port: str = "5432",
    database: str = "ruletrace",
) -> str:
    credentials = username
    if password:
        credentials += f":{password}"
    return f"{driver}://{credentials}@{host}:{port}/{database}"


def test_accepts_approved_local_postgresql_target():
    target = validate_migration_target(database_url())

    assert target.driver == "postgresql+psycopg"
    assert target.host == "127.0.0.1"
    assert target.port == 5432
    assert target.database == "ruletrace"
    assert target.username == "ruletrace_app"
    assert "password" not in repr(target)


@pytest.mark.parametrize(
    "host", ["db.example.test", "localhost", "127.0.0.2"]
)
def test_rejects_non_loopback_hosts(host: str):
    with pytest.raises(MigrationTargetError):
        validate_migration_target(database_url(host=host))


def test_rejects_wrong_port():
    with pytest.raises(MigrationTargetError, match="port"):
        validate_migration_target(database_url(port="5433"))


def test_rejects_wrong_database():
    with pytest.raises(MigrationTargetError, match="database"):
        validate_migration_target(database_url(database="other_database"))


def test_rejects_wrong_username():
    with pytest.raises(MigrationTargetError, match="username"):
        validate_migration_target(database_url(username="other_user"))


def test_rejects_wrong_driver():
    with pytest.raises(MigrationTargetError, match="driver"):
        validate_migration_target(database_url(driver="postgresql"))


def test_rejects_missing_password():
    with pytest.raises(MigrationTargetError, match="password"):
        validate_migration_target(database_url(password=""))


def test_rejects_placeholder_password():
    with pytest.raises(MigrationTargetError, match="password"):
        validate_migration_target(database_url(password="CHANGE_ME"))


def test_accepts_url_encoded_reserved_password_characters():
    encoded_password = quote("fixture:@/ password", safe="")

    target = validate_migration_target(database_url(password=encoded_password))

    assert target.host == "127.0.0.1"
    assert target.database == "ruletrace"


def test_malformed_url_error_does_not_expose_input():
    malformed_url = (
        "postgresql+psycopg://ruletrace_app:fixture-secret@127.0.0.1:"
        "not-a-port/ruletrace"
    )

    with pytest.raises(MigrationTargetError) as error:
        validate_migration_target(malformed_url)

    assert "fixture-secret" not in str(error.value)
    assert malformed_url not in str(error.value)


def test_target_error_does_not_expose_password_or_complete_url():
    unsafe_url = database_url(
        password="fixture-secret",
        host="remote.example.test",
    )

    with pytest.raises(MigrationTargetError) as error:
        validate_migration_target(unsafe_url)

    assert "fixture-secret" not in str(error.value)
    assert unsafe_url not in str(error.value)


def test_rejects_query_overrides():
    target_with_query = f"{database_url()}?host=remote.example.test"

    with pytest.raises(MigrationTargetError, match="query"):
        validate_migration_target(target_with_query)
