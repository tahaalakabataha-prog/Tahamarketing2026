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

def test_http_middleware_returns_401_403_and_allows_admin(monkeypatch, tmp_path):
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient
    import security_auth

    monkeypatch.setenv("AUTH_SECRET", "test-secret-that-is-long-enough-for-unit-tests")
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "http-auth.sqlite3"))
    auth = importlib.reload(security_auth)
    app = FastAPI()
    app.middleware("http")(auth.require_team_auth)

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/private")
    def private(request: Request):
        return {"email": request.state.user["email"]}

    @app.get("/api/users")
    def users():
        return {"ok": True}

    @app.post("/api/logout")
    def logout(request: Request):
        auth.revoke_session(request)
        return {"ok": True}

    auth.create_user("admin@example.test", "Admin", "a-very-long-test-password", "admin")
    auth.create_user("marketer@example.test", "Marketer", "a-very-long-test-password", "marketer")
    admin = auth.login("admin@example.test", "a-very-long-test-password")["access_token"]
    marketer = auth.login("marketer@example.test", "a-very-long-test-password")["access_token"]

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        missing = client.get("/api/private")
        assert missing.status_code == 401
        assert "detail" in missing.json()
        assert client.get("/api/private", headers={"Authorization": "Bearer invalid"}).status_code == 401
        marketer_headers = {"Authorization": f"Bearer {marketer}"}
        admin_headers = {"Authorization": f"Bearer {admin}"}
        assert client.get("/api/private", headers=marketer_headers).status_code == 200
        assert client.get("/api/users", headers=marketer_headers).status_code == 403
        assert client.get("/api/users", headers=admin_headers).status_code == 200
        assert client.post("/api/logout", headers=marketer_headers).status_code == 200
        assert client.get("/api/private", headers=marketer_headers).status_code == 401
        assert client.get("/api/private", headers=admin_headers).status_code == 200


def test_first_admin_is_one_time_and_accepts_internal_username(monkeypatch, tmp_path):
    from fastapi import HTTPException
    import pytest
    monkeypatch.setenv("AUTH_SECRET", "test-secret-that-is-long-enough-for-unit-tests")
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "first-admin.sqlite3"))
    monkeypatch.setenv("FIRST_ADMIN_SETUP_CODE", "test-only-setup-code-long-enough")
    import security_auth
    auth = importlib.reload(security_auth)
    assert auth.first_admin_status()["setup_required"]
    with pytest.raises(HTTPException) as exc:
        auth.setup_first_admin("taha", "123456", "wrong")
    assert exc.value.status_code == 403
    assert auth.first_admin_status()["setup_required"]
    result = auth.setup_first_admin("taha", "123456", "test-only-setup-code-long-enough")
    assert result["user"]["role"] == "admin"
    assert auth.login("taha", "123456")["user"]["role"] == "admin"
    assert not auth.first_admin_status()["setup_required"]
    with pytest.raises(HTTPException) as exc:
        auth.setup_first_admin("other", "123456", "test-only-setup-code-long-enough")
    assert exc.value.status_code == 409
