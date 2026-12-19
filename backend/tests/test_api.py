"""API tests: auth, RBAC, demo, two-person isolation, notification honesty, audit chain."""
import time

import pytest
from fastapi.testclient import TestClient

from kausalyx.api import create_app
from kausalyx.config import Settings


def _make_client(tmp_path_factory, monkeypatch_module):
    d = tmp_path_factory.mktemp("kx")
    for k, v in {"KX_DB_PATH": str(d / "kx.db"), "KX_ADMIN_PASSWORD": "admin-pass-123",
                 "KX_ANALYST_PASSWORD": "analyst-pass-123", "KX_VIEWER_PASSWORD": "viewer-pass-123",
                 "KX_ISOLATION_ADAPTER": "simulated", "KX_JWT_SECRET": "t" * 40, "KX_INGEST_TOKEN": "ingest-abc",
                 "KX_COLLECTOR_KEYS": "sim-collector=k0123456789,hostwatch=hw-test-key-0123", "KX_ANALYST_MODEL": ""}.items():
        monkeypatch_module.setenv(k, v)
    return TestClient(create_app(Settings()))


@pytest.fixture(scope="module")
def client(tmp_path_factory, monkeypatch_module):
    """Store used for the simulated demo incident."""
    with _make_client(tmp_path_factory, monkeypatch_module) as c:
        yield c


@pytest.fixture(scope="module")
def live(tmp_path_factory, monkeypatch_module):
    """A separate store for live ingest: v1 never mixes demo and live data in one store."""
    with _make_client(tmp_path_factory, monkeypatch_module) as c:
        yield c


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


_TOKENS: dict = {}


def auth(c, user):
    # one login per user and client: the login rate limit is part of what the API enforces
    key = (id(c), user)
    if key not in _TOKENS:
        r = c.post("/api/auth/login", json={"username": user, "password": f"{user}-pass-123"})
        assert r.status_code == 200
        _TOKENS[key] = {"authorization": f"Bearer {r.json()['token']}"}
    return _TOKENS[key]


@pytest.fixture(scope="module")
def incident(client):
    a = auth(client, "admin")
    assert client.post("/api/demo/run", json={"scenario": "coordinated_relay_file", "speed": 2000}, headers=a).status_code == 200
    for _ in range(200):
        o = client.get("/api/overview", headers=a).json()
        if not o["demo"]["running"]:
            break
        time.sleep(0.2)
    assert o["demo"]["result"]["conventional_alerts_on_injected"] == 0
    return o["demo"]["result"]["kausalyx_incidents"][0]


def test_endpoints_require_auth(client):
    assert client.get("/api/incidents").status_code == 401
    assert client.post("/api/ingest", json={"events": []}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401


def test_viewer_cannot_act(client, incident):
    v = auth(client, "viewer")
    assert client.post(f"/api/incidents/{incident}/status", json={"status": "investigating"}, headers=v).status_code == 403
    assert client.get("/api/users", headers=v).status_code == 403


def test_incident_detail_graph_and_reports(client, incident):
    v = auth(client, "viewer")
    d = client.get(f"/api/incidents/{incident}", headers=v).json()
    assert d["reconstruction"]["simulated"] is True and len(d["incident"]["agents"]) == 3
    assert client.get(f"/api/incidents/{incident}/graph", headers=v).json()["edges"]
    assert "SIMULATED" in client.get(f"/api/incidents/{incident}/report?kind=executive", headers=v).text


def test_inapp_notification_is_stored_not_claimed_delivered_elsewhere(client, incident):
    d = client.get(f"/api/incidents/{incident}", headers=auth(client, "viewer")).json()
    assert d["notifications"] and {n["status"] for n in d["notifications"]} <= {"stored", "failed", "not_configured"}


def test_isolation_requires_a_second_person(client, incident):
    n, a = auth(client, "analyst"), auth(client, "admin")
    d = client.get(f"/api/incidents/{incident}", headers=n).json()
    wl = d["reconstruction"]["agents"][0]["workload_id"]
    req = client.post(f"/api/incidents/{incident}/isolation", json={"workload_id": wl, "reason": "contain"}, headers=a).json()
    assert client.post(f"/api/isolation/{req['id']}/decision", json={"approve": True}, headers=a).status_code == 409
    assert client.post(f"/api/isolation/{req['id']}/decision", json={"approve": True}, headers=n).status_code == 403
    rel = client.post(f"/api/isolation/{req['id']}/decision", json={"approve": True}, headers=a)
    assert rel.status_code == 409  # still the requester


def test_isolation_executes_on_simulated_workload_only_after_approval(client, incident):
    n, a = auth(client, "analyst"), auth(client, "admin")
    d = client.get(f"/api/incidents/{incident}", headers=n).json()
    wl = d["reconstruction"]["agents"][1]["workload_id"]
    req = client.post(f"/api/incidents/{incident}/isolation", json={"workload_id": wl, "reason": "contain"}, headers=n).json()
    wrong = client.post(f"/api/isolation/{req['id']}/decision", json={"approve": True}, headers=a)
    assert wrong.status_code == 409 and "restate" in wrong.json()["detail"]   # v1: approval restates the target
    out = client.post(f"/api/isolation/{req['id']}/decision", json={"approve": True, "workload_id": wl}, headers=a).json()
    assert out["status"] == "executed" and "no real process" in out["result"]


def test_isolation_refuses_workload_outside_incident(client, incident):
    r = client.post(f"/api/incidents/{incident}/isolation", json={"workload_id": "wl-other", "reason": "x" * 10},
                    headers=auth(client, "analyst"))
    assert r.status_code == 400


def test_confirmation_needs_admin_and_a_verification_note(client, incident):
    assert client.post(f"/api/incidents/{incident}/confirm", json={"verification": "checked logs on host and sandbox"},
                       headers=auth(client, "analyst")).status_code == 403
    assert client.post(f"/api/incidents/{incident}/confirm", json={"verification": "short"},
                       headers=auth(client, "admin")).status_code == 422


def test_ingest_validates_and_reports_rejections(live):
    client = live
    r = client.post("/api/ingest", json={"events": [{"bad": 1}]}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
    assert r.json()["counts"]["rejected"] == 1


def test_audit_chain_is_intact(client, incident):
    a = client.get("/api/audit", headers=auth(client, "admin")).json()
    assert a["chain_valid"] is True and a["entries"]


def test_websocket_takes_token_in_first_message_not_url(client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws") as ws:
            ws.send_text('{"token": "forged"}')
            ws.receive_text()
    token = auth(client, "viewer")["authorization"][7:]
    with client.websocket_connect("/api/ws") as ws:
        ws.send_text('{"token": "%s"}' % token)  # accepted: no close frame


def test_oversized_nested_metadata_is_rejected(live):
    client = live
    ev = {"event_id": "big-1", "timestamp": "2026-01-01T00:00:00+00:00", "agent_id": "a", "workload_id": "w",
          "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read", "resource": "/x",
          "action": "read", "source": "sim-collector", "metadata": {"blob": [["x" * 500] * 40]}}
    ev["signature"] = __import__("kausalyx.integrity", fromlist=["sign"]).sign(ev, b"k0123456789")
    r = client.post("/api/ingest", json={"events": [ev]}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
    assert r.json()["counts"]["rejected"] == 1 and "metadata larger" in r.json()["reasons"][0]


def test_unsigned_sources_rejected_when_signatures_required(live):
    client = live
    # the ingest endpoint closes over the app's Settings; flip the flag on that same object
    ingest = next(r.endpoint for r in client.app.routes if getattr(r, "path", "") == "/api/ingest")
    cfg = next(c.cell_contents for c in ingest.__closure__ if type(c.cell_contents).__name__ == "Settings")
    cfg.require_signatures = True
    try:
        ev = {"event_id": "uns-1", "timestamp": "2026-01-01T00:00:00+00:00", "agent_id": "a", "workload_id": "w",
              "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read", "resource": "/x",
              "action": "read", "source": "unknown-collector", "metadata": {}}
        r = client.post("/api/ingest", json={"events": [ev]}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
        assert r.json()["counts"]["rejected"] == 1 and "unsigned source" in r.json()["reasons"][0]
    finally:
        cfg.require_signatures = True   # the secure-mode default this client runs with


def test_forged_or_unsigned_event_from_a_keyed_source_is_rejected_in_secure_mode(live):
    client = live
    from datetime import datetime, timezone
    from kausalyx import integrity
    ev = {"event_id": "forge-1", "timestamp": datetime.now(timezone.utc).isoformat(), "agent_id": "a", "workload_id": "w",
          "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read", "resource": "/x",
          "action": "read", "source": "hostwatch", "metadata": {}}
    bad = {**ev, integrity.SIGNATURE_FIELD: integrity.sign(ev, b"wrong-key")}
    good = {**ev, "event_id": "forge-2"}
    good[integrity.SIGNATURE_FIELD] = integrity.sign(good, b"hw-test-key-0123")
    r = client.post("/api/ingest", json={"events": [ev, bad, good]}, headers={"x-kausalyx-ingest-token": "ingest-abc"}).json()
    assert r["counts"] == {"accepted": 1, "duplicate": 0, "rejected": 2}
    assert all("signature missing or invalid" in x for x in r["reasons"])


def test_collector_health_reports_capabilities_and_gaps(live):
    client = live
    from kausalyx.hostwatch import HostWatch
    sent = []
    hw = HostWatch(["x=never-matches-anything-kx"], [], [], sent.append, key=b"hw-test-key-0123", host_id="hw-test-host")
    hw.heartbeat()
    hw.emit("lab-agent", "file", "file_write", "/tmp/a", "write", "w")
    next(hw.seq)  # one event lost in transit
    hw.emit("lab-agent", "file", "file_write", "/tmp/b", "write", "w")
    r = client.post("/api/ingest", json={"events": sent}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
    assert r.json()["counts"]["accepted"] == 3
    rows = client.get("/api/collectors", headers=auth(client, "viewer")).json()
    row = next(c for c in rows if c["instance"] == hw.instance)
    assert row["status"] == "reporting" and row["missing_events"] == 1
    assert row["capabilities"]["dns_query"].startswith("not observed")
    agents = {a["agent_id"] for a in client.get("/api/agents", headers=auth(client, "viewer")).json()}
    assert "lab-agent" in agents and not any(a.startswith("collector:") for a in agents)


def test_deeply_nested_metadata_is_rejected(live):
    client = live
    deep: dict = {"v": 1}
    for _ in range(8):
        deep = {"n": deep}
    ev = {"event_id": "deep-1", "timestamp": "2026-01-01T00:00:00+00:00", "agent_id": "a", "workload_id": "w",
          "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read", "resource": "/x",
          "action": "read", "source": "sim-collector", "metadata": deep}
    ev["signature"] = __import__("kausalyx.integrity", fromlist=["sign"]).sign(ev, b"k0123456789")
    r = client.post("/api/ingest", json={"events": [ev]}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
    assert r.json()["counts"]["rejected"] == 1 and "nested deeper" in r.json()["reasons"][0]


def test_health_and_config_state_the_security_mode(client):
    assert client.get("/api/health").json()["mode"] == "secure"
    cfg = client.get("/api/config", headers=auth(client, "admin")).json()
    assert cfg["require_signatures"] is True and cfg["mode"] == "secure"


def test_secure_mode_refuses_unsafe_settings_and_dev_mode_lists_them(monkeypatch):
    monkeypatch.delenv("KX_JWT_SECRET", raising=False)
    monkeypatch.delenv("KX_REQUIRE_SIGNATURES", raising=False)
    monkeypatch.delenv("KX_ALLOW_FUTURE_TIMESTAMPS", raising=False)
    monkeypatch.setenv("KX_MODE", "secure")
    with pytest.raises(ValueError, match="KX_JWT_SECRET is required"):
        Settings()
    monkeypatch.setenv("KX_JWT_SECRET", "s" * 40)
    monkeypatch.setenv("KX_ALLOW_FUTURE_TIMESTAMPS", "1")
    with pytest.raises(ValueError, match="refused in secure mode"):
        Settings()
    monkeypatch.setenv("KX_MODE", "dev")
    dev = Settings()
    assert dev.require_signatures is False
    assert dev.security_warnings[0].startswith("DEVELOPMENT MODE")
    assert any("unsigned" in w for w in dev.security_warnings)


def test_reconstruction_states_how_much_of_the_chain_was_observed(client, incident):
    a = auth(client, "viewer")
    body = client.get(f"/api/incidents/{incident}", headers=a).json()["reconstruction"]
    assert body["chain_status"] in {"confirmed_observed", "partially_observed", "inferred", "unverified_hypothesis"}
    assert isinstance(body["unobserved"], list) and body["impact_indicators"]
    summary = next(i for i in client.get("/api/incidents", headers=a).json() if i["id"] == incident)
    assert summary["chain_status"] == body["chain_status"]


# keep last: it fills the test client's failed-login buckets for a minute
def test_login_is_throttled_per_account_across_addresses(client):
    for _ in range(10):
        client.post("/api/auth/login", json={"username": "viewer2", "password": "wrong"},
                    headers={"x-forwarded-for": "ignored"})
    r = client.post("/api/auth/login", json={"username": "viewer2", "password": "wrong"})
    assert r.status_code == 429


def test_status_lifecycle_and_history_over_the_api(client, incident):
    n = auth(client, "analyst")
    assert client.post(f"/api/incidents/{incident}/status", json={"status": "contained"}, headers=n).status_code == 422
    r = client.post(f"/api/incidents/{incident}/status", json={"status": "benign", "note": "x"}, headers=n)
    assert r.status_code == 409 and "reason" in r.json()["detail"]
    h = client.get(f"/api/incidents/{incident}/history", headers=auth(client, "viewer"))
    assert h.status_code == 200 and isinstance(h.json(), list)
