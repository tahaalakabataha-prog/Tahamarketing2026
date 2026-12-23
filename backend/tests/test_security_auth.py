"""Regression tests for the standalone team authentication module."""
import importlib
from starlette.requests import Request
from fastapi import HTTPException


def _request(token=None):
    headers = []
    if token:
        headers.append((b"authorization", f"Bearer {token}".encode()))
    return Request({"type": "http", "http_version": "1.1", "method": "GET",
                    "scheme": "http", "path": "/", "raw_path": b"/",
                    "query_string": b"", "headers": headers,
                    "server": ("testserver", 80), "client": ("testclient", 123)})


def test_password_hash_and_session_lifecycle(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTH_SECRET", "test-secret-that-is-long-enough-for-unit-tests")
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "auth.sqlite3"))
    import security_auth
    auth = importlib.reload(security_auth)

    auth.create_user("owner@example.test", "Owner", "a-very-long-test-password", "admin")
    result = auth.login("owner@example.test", "a-very-long-test-password")
    user = auth.current_user(_request(result["access_token"]))
    assert user["email"] == "owner@example.test"

    auth.revoke_session(_request(result["access_token"]))
    try:
        auth.current_user(_request(result["access_token"]))
        assert False, "revoked token must be rejected"
    except HTTPException as exc:
        assert exc.status_code == 401


def test_wrong_password_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTH_SECRET", "test-secret-that-is-long-enough-for-unit-tests")
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "auth.sqlite3"))
    import security_auth
    auth = importlib.reload(security_auth)
    auth.create_user("member@example.test", "Member", "a-very-long-test-password")
    try:
        auth.login("member@example.test", "wrong-password")
        assert False, "wrong password must be rejected"
    except HTTPException as exc:
        assert exc.status_code == 401

def test_auth_db_path_is_resolved_after_module_import(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTH_SECRET", "test-secret-that-is-long-enough-for-unit-tests")
    initial_path = tmp_path / "initial.sqlite3"
    configured_path = tmp_path / "configured" / "auth.sqlite3"
    monkeypatch.setenv("AUTH_DB_PATH", str(initial_path))

    import security_auth
    auth = importlib.reload(security_auth)

    # Simulate backend/.env being loaded after security_auth was imported.
    monkeypatch.setenv("AUTH_DB_PATH", str(configured_path))
    auth.create_user("path@example.test", "Path Test", "a-very-long-test-password")

    assert configured_path.exists()
    assert not initial_path.exists()
