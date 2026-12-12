import hashlib
import hmac

import pytest
from starlette.requests import Request

from backend.app.core.exceptions import AppError
from backend.app.core.security_controls import (
    consume_rate_limit,
    enforce_rate_limit,
    record_security_event,
)
from backend.app.db.models.security import SecurityAuditEvent, SecurityRateLimitBucket


def test_rate_limit_counter_is_shared_and_resets_on_new_window(database):
    _engine, factory = database
    with factory() as session:
        assert enforce_rate_limit(session, "test-scope", "client-a", 2, hash_key="unit-test-security-hash-key", now=120) == 1
        assert enforce_rate_limit(session, "test-scope", "client-a", 2, hash_key="unit-test-security-hash-key", now=121) == 2
        with pytest.raises(AppError):
            enforce_rate_limit(session, "test-scope", "client-a", 2, hash_key="unit-test-security-hash-key", now=122)
        assert enforce_rate_limit(session, "test-scope", "client-a", 2, hash_key="unit-test-security-hash-key", now=180) == 1


def test_rate_limit_identifiers_are_stored_as_hashes(database):
    _engine, factory = database
    raw_identity = "203.0.113.25"
    with factory() as session:
        consume_rate_limit(session, "client-ip", raw_identity, hash_key="unit-test-security-hash-key", now=600)
        row = session.query(SecurityRateLimitBucket).one()
        expected = hmac.new(b"unit-test-security-hash-key", f"ruletrace:client-ip:{raw_identity}".encode(), hashlib.sha256).hexdigest()
        assert row.key_hash == expected
        assert raw_identity not in row.key_hash


def test_security_audit_event_stores_only_hashed_ip_and_safe_metadata(database):
    _engine, factory = database
    raw_ip = "203.0.113.10"
    request = Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/overview",
            "raw_path": b"/api/v1/overview",
            "query_string": b"",
            "headers": [],
            "client": (raw_ip, 43210),
            "server": ("testserver", 80),
        }
    )
    request.state.request_id = "audit-test-request"

    with factory() as session:
        record_security_event(
            session,
            request,
            event_type="authorization_granted",
            outcome="granted",
            metadata={"permission": "case:read"},
            hash_key="unit-test-security-hash-key",
        )
        event = session.query(SecurityAuditEvent).one()
        assert event.request_id == "audit-test-request"
        assert event.request_path == "/api/v1/overview"
        assert event.source_ip_hash
        assert raw_ip not in event.source_ip_hash
        assert event.event_metadata == {"permission": "case:read"}
        assert event.actor_subject_id is None
