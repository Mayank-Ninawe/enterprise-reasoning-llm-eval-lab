from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


def test_postgres_security_audit_events_are_append_only(postgres_test_engine):
    event_id = uuid4()
    with postgres_test_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO security_audit_events "
                "(id, event_type, outcome, request_id, http_method, request_path, metadata) "
                "VALUES (:id, 'authentication_denied', 'denied', 'append-only-test', "
                "'GET', '/api/v1/overview', '{}'::json)"
            ),
            {"id": event_id},
        )

    with pytest.raises(DBAPIError), postgres_test_engine.begin() as connection:
        connection.execute(
            text("UPDATE security_audit_events SET outcome = 'granted' WHERE id = :id"),
            {"id": event_id},
        )

    with postgres_test_engine.connect() as connection:
        outcome = connection.execute(
            text("SELECT outcome FROM security_audit_events WHERE id = :id"),
            {"id": event_id},
        ).scalar_one()
    assert outcome == "denied"

    with pytest.raises(DBAPIError), postgres_test_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM security_audit_events WHERE id = :id"),
            {"id": event_id},
        )
