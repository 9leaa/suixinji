"""Unit tests for multi-user TenantAuthManager (api_keys, space isolation, revoke, rate limit)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine

from memory.multi_tenant import TenantAuthManager


@pytest.fixture
def sqlite_auth(monkeypatch):
    # SQLite in-memory engine works with our portable DDL (TIMESTAMPTZ -> text/numeric affinity, now() patched below).
    # We test pure SQLite-compatible flow by mocking engine execution or using an in-memory SQLite DB with a now() UDF.
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        conn.connection.create_function("now", 0, lambda: "2026-12-30T12:00:00+08:00")
    # Ensure every connection gets the now() SQLite UDF.
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _add_now(dbapi_conn, _rec):
        dbapi_conn.create_function("now", 0, lambda: "2026-12-30T12:00:00+08:00")

    monkeypatch.setenv("M9_OWNER_TOKEN", "admin-secret-token")
    monkeypatch.setenv("M9_SPACE_ID", "*")
    return TenantAuthManager(engine, rate_limiter=None)


def test_issue_isolate_rate_limit_and_revoke(sqlite_auth: TenantAuthManager):
    alice = sqlite_auth.issue_key("alice", label="Alice DSH", rpm_limit=2, daily_limit=10)
    bob = sqlite_auth.issue_key("bob", label="Bob DSH", rpm_limit=5, daily_limit=10)

    assert alice["api_key"].startswith("sxj_")
    assert alice["space_id"] != bob["space_id"]

    # List keys must never return plaintext api_key or key_hash.
    listed = sqlite_auth.list_keys()
    assert len(listed) == 2
    assert all("api_key" not in k and "key_hash" not in k for k in listed)

    # Auto-binding when requested_space_id is omitted.
    ident = sqlite_auth.authenticate(f"Bearer {alice['api_key']}", action="ask")
    assert ident.user_id == "alice"
    assert ident.space_id == alice["space_id"]
    assert ident.is_admin is False

    # Cross-space access MUST be rejected with 403!
    with pytest.raises(HTTPException) as exc_cross:
        sqlite_auth.authenticate(f"Bearer {alice['api_key']}", requested_space_id=bob["space_id"], action="ask")
    assert exc_cross.value.status_code == 403

    # Second call in same minute succeeds (rpm_limit=2); third call triggers HTTP 429!
    sqlite_auth.authenticate(f"Bearer {alice['api_key']}", requested_space_id=alice["space_id"], action="ask")
    with pytest.raises(HTTPException) as exc_rl:
        sqlite_auth.authenticate(f"Bearer {alice['api_key']}", requested_space_id=alice["space_id"], action="ask")
    assert exc_rl.value.status_code == 429
    assert "Retry-After" in (exc_rl.value.headers or {})

    # Revoke Bob's key -> immediate 403.
    assert sqlite_auth.revoke_key(bob["key_id"]) is True
    with pytest.raises(HTTPException) as exc_rev:
        sqlite_auth.authenticate(f"Bearer {bob['api_key']}", action="ask")
    assert exc_rev.value.status_code == 403

    # Admin owner token still works across spaces and requires admin check.
    admin = sqlite_auth.require_admin("Bearer admin-secret-token")
    assert admin.is_admin is True
    with pytest.raises(HTTPException) as exc_non_admin:
        sqlite_auth.require_admin(f"Bearer {alice['api_key']}")
    assert exc_non_admin.value.status_code == 403
