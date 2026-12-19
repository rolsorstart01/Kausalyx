"""v0.2 security regression checks: the benchmark and latency work must not weaken any control.

Most controls already have focused tests (test_api.py, test_core.py); this file adds the ones that had
none and pins the deployment hardening, so a later change that relaxes them fails loudly.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kausalyx.api import create_app
from kausalyx.config import Settings
from kausalyx.correlation import EngineConfig

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    for k, v in {"KX_DB_PATH": str(tmp_path / "kx.db"), "KX_ADMIN_PASSWORD": "admin-pass-123",
                 "KX_ANALYST_PASSWORD": "analyst-pass-123", "KX_VIEWER_PASSWORD": "viewer-pass-123",
                 "KX_JWT_SECRET": "s" * 40, "KX_INGEST_TOKEN": "ingest-xyz", "KX_INGEST_RATE_PER_MIN": "3",
                 "KX_COLLECTOR_KEYS": "hostwatch=hw-key-0123456789", "KX_ANALYST_MODEL": ""}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("KX_MODE", raising=False)
    monkeypatch.delenv("KX_REQUIRE_SIGNATURES", raising=False)
    with TestClient(create_app(Settings())) as c:
        yield c


def test_secure_mode_is_the_default(monkeypatch):
    monkeypatch.delenv("KX_MODE", raising=False)
    monkeypatch.delenv("KX_REQUIRE_SIGNATURES", raising=False)
    monkeypatch.delenv("KX_JWT_SECRET", raising=False)
    with pytest.raises(ValueError):
        Settings()  # no secret, no start
    monkeypatch.setenv("KX_JWT_SECRET", "s" * 40)
    s = Settings()
    assert s.mode == "secure" and s.require_signatures is True and s.allow_replay is False


def test_ingest_rate_limit_is_enforced(app_client):
    h = {"x-kausalyx-ingest-token": "ingest-xyz"}
    codes = [app_client.post("/api/ingest", json={"events": []}, headers=h).status_code for _ in range(4)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def test_ingest_needs_the_token(app_client):
    assert app_client.post("/api/ingest", json={"events": []}).status_code == 401
    assert app_client.post("/api/ingest", json={"events": []},
                           headers={"x-kausalyx-ingest-token": "wrong"}).status_code == 401


def test_engine_config_rejects_unbounded_late_tolerance(app_client):
    r = app_client.post("/api/auth/login", json={"username": "admin", "password": "admin-pass-123"})
    h = {"authorization": f"Bearer {r.json()['token']}"}
    base = {k: v for k, v in EngineConfig().__dict__.items()}
    assert app_client.put("/api/config/engine", json=base | {"late_tolerance_s": 1e9}, headers=h).status_code == 400
    assert app_client.put("/api/config/engine", json=base, headers=h).status_code == 200
    v = app_client.post("/api/auth/login", json={"username": "viewer", "password": "viewer-pass-123"}).json()["token"]
    assert app_client.put("/api/config/engine", json=base,
                          headers={"authorization": f"Bearer {v}"}).status_code == 403


def test_stored_engine_config_without_new_field_still_loads():
    """Backward compatibility: configs saved by v0.1 have no late_tolerance_s."""
    old = {k: v for k, v in EngineConfig().__dict__.items() if k != "late_tolerance_s"}
    assert EngineConfig.from_dict(old).late_tolerance_s == EngineConfig().late_tolerance_s


def test_container_hardening_is_unchanged():
    compose = (ROOT / "docker-compose.yml").read_text()
    docker = (ROOT / "Dockerfile").read_text()
    for must in ("read_only: true", "cap_drop: [ALL]", "no-new-privileges:true"):
        assert must in compose
    for never in ("privileged", "docker.sock", "cap_add", "network_mode: host", "pid: host"):
        assert never not in compose
    assert "USER kx" in docker
