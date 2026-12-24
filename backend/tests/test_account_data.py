"""Account data export and erasure, and the response security headers."""
import json

import pytest
from fastapi.testclient import TestClient

from kausalyx.api import create_app
from kausalyx.config import Settings


@pytest.fixture()
def client(tmp_path, monkeypatch):
    for k, v in {"KX_DB_PATH": str(tmp_path / "kx.db"), "KX_ADMIN_PASSWORD": "admin-pass-123",
                 "KX_ANALYST_PASSWORD": "analyst-pass-123", "KX_VIEWER_PASSWORD": "viewer-pass-123",
                 "KX_JWT_SECRET": "t" * 40, "KX_ANALYST_MODEL": ""}.items():
        monkeypatch.setenv(k, v)
    with TestClient(create_app(Settings())) as c:
        yield c


def _auth(c, user):
    r = c.post("/api/auth/login", json={"username": user, "password": f"{user}-pass-123"})
    assert r.status_code == 200
    return {"authorization": f"Bearer {r.json()['token']}"}


def test_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert "max-age=" in h["strict-transport-security"]
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert "camera=()" in h["permissions-policy"]


def test_export_own_account(client):
    v = _auth(client, "viewer")
    r = client.get("/api/auth/me/export", headers=v)
    assert r.status_code == 200
    body = r.json()
    assert body["account"]["username"] == "viewer"
    assert "pw_hash" not in body["account"]
    assert any(e["action"] == "login" for e in body["audit_entries"])


def test_export_requires_sign_in(client):
    assert client.get("/api/auth/me/export").status_code == 401


def test_delete_own_account_needs_password_and_removes_row(client):
    v = _auth(client, "viewer")
    assert client.post("/api/auth/me/delete", json={"password": "wrong-password"}, headers=v).status_code == 403
    assert client.post("/api/auth/me/delete", json={"password": "viewer-pass-123"}, headers=v).status_code == 200
    # the token of a deleted account stops working at once
    assert client.get("/api/auth/me", headers=v).status_code == 401
    a = _auth(client, "admin")
    assert "viewer" not in [u["username"] for u in client.get("/api/users", headers=a).json()]


def test_admin_deletes_other_user_but_not_self_or_last_admin(client):
    a = _auth(client, "admin")
    n = _auth(client, "analyst")
    assert client.delete("/api/users/admin", headers=n).status_code == 403
    assert client.delete("/api/users/admin", headers=a).status_code == 409
    assert client.post("/api/auth/me/delete", json={"password": "admin-pass-123"}, headers=a).status_code == 409
    assert client.get("/api/users/analyst/export", headers=a).status_code == 200
    assert client.delete("/api/users/analyst", headers=a).status_code == 200
    assert client.delete("/api/users/analyst", headers=a).status_code == 404


def test_deleting_an_account_closes_its_live_stream(client):
    from starlette.websockets import WebSocketDisconnect
    a = _auth(client, "admin")
    token = _auth(client, "viewer")["authorization"][7:]
    ws_route = next(r.endpoint for r in client.app.routes if getattr(r, "path", "") == "/api/ws")
    svc = next(c.cell_contents for c in ws_route.__closure__ if getattr(c.cell_contents, "__name__", "") == "svc")
    with client.websocket_connect("/api/ws") as ws:
        ws.send_text(json.dumps({"token": token}))
        assert json.loads(ws.receive_text())["type"] == "hello"
        assert client.delete("/api/users/viewer", headers=a).status_code == 200
        svc().hub.publish({"type": "probe"})  # the next update must not reach the deleted account
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_text()
        assert closed.value.code == 4401
