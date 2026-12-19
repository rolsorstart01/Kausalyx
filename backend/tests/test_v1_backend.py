"""v1 backend: live-update hub, WebSocket rules, transactional ingest, pagination, stable incident ids,
retention, backup / verify / restore, OpenAPI export, secure-mode docs."""
import asyncio
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from kausalyx import admin, auth
from kausalyx.api import create_app
from kausalyx.config import Settings
from kausalyx.db import check_file, restore_file
from kausalyx.service import MAX_SUBSCRIBER_BACKLOG, MAX_WS_SUBSCRIBERS, Hub


def test_hub_numbers_messages_marks_slow_clients_and_caps_subscribers():
    h = Hub()
    fast, slow = h.subscribe(), h.subscribe()
    for i in range(MAX_SUBSCRIBER_BACKLOG + 5):
        h.publish({"type": "event", "i": i})
        if not fast.queue.empty():
            fast.queue.get_nowait()
    assert slow.lagged.is_set() and slow not in h.subscribers and h.dropped_clients == 1
    assert fast in h.subscribers and not fast.lagged.is_set()
    assert h.seq == MAX_SUBSCRIBER_BACKLOG + 5
    h2 = Hub()
    subs = [h2.subscribe() for _ in range(MAX_WS_SUBSCRIBERS)]
    assert all(subs) and h2.subscribe() is None


def test_publish_from_a_worker_thread_reaches_the_loop():
    async def run():
        h = Hub()
        h.bind(asyncio.get_running_loop())
        sub = h.subscribe()
        await asyncio.to_thread(h.publish, {"type": "event"})
        return await asyncio.wait_for(sub.queue.get(), 2)
    assert asyncio.run(run())["seq"] == 1


@pytest.fixture()
def env(tmp_path, monkeypatch):
    vals = {"KX_DB_PATH": str(tmp_path / "kx.db"), "KX_ADMIN_PASSWORD": "admin-pass-123", "KX_JWT_SECRET": "t" * 40,
            "KX_INGEST_TOKEN": "ingest-abc", "KX_ANALYST_MODEL": "", "KX_MODE": "dev",
            "KX_ISOLATION_ADAPTER": "simulated"}
    for k, v in vals.items():
        monkeypatch.setenv(k, v)
    return tmp_path


def login(c):
    r = c.post("/api/auth/login", json={"username": "admin", "password": "admin-pass-123"})
    return r.json()["token"], {"authorization": f"Bearer {r.json()['token']}"}


def run_demo(c, h):
    assert c.post("/api/demo/run", json={"scenario": "coordinated_relay_file", "speed": 2000}, headers=h).status_code == 200
    for _ in range(200):
        o = c.get("/api/overview", headers=h).json()
        if not o["demo"]["running"]:
            return o
        time.sleep(0.2)
    raise AssertionError("demo did not finish")


def test_websocket_hello_bad_token_and_expiry(env):
    with TestClient(create_app(Settings())) as c:
        token, _ = login(c)
        with c.websocket_connect("/api/ws") as ws:
            ws.send_text(json.dumps({"token": token}))
            assert json.loads(ws.receive_text())["type"] == "hello"
        with c.websocket_connect("/api/ws") as ws:
            ws.send_text(json.dumps({"token": "nope"}))
            with pytest.raises(Exception):
                ws.receive_text()
        short = auth.issue_token("admin", "admin", "t" * 40, 1)
        with c.websocket_connect("/api/ws") as ws:
            ws.send_text(json.dumps({"token": short}))
            assert json.loads(ws.receive_text())["type"] == "hello"
            time.sleep(1.2)
            with pytest.raises(Exception):  # closed with 4401 once the token has expired
                ws.receive_text()


def test_failed_storage_rolls_back_and_engine_matches_database(env, monkeypatch):
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        from datetime import datetime, timezone
        ev = {"event_id": "x-0", "timestamp": datetime.now(timezone.utc).isoformat(), "agent_id": "a", "workload_id": "w",
              "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read", "resource": "/x",
              "action": "read", "source": "test"}
        assert c.post("/api/ingest", json={"events": [ev]}, headers={"x-kausalyx-ingest-token": "ingest-abc"}).status_code == 200
        before = c.get("/api/overview", headers=h).json()["events"]
        assert before >= 1
        from kausalyx import service as svcmod
        real = svcmod.Service._after_ingest

        def boom(self, res, outbox):
            raise sqlite3.OperationalError("database or disk is full")
        monkeypatch.setattr(svcmod.Service, "_after_ingest", boom)
        ev = {**ev, "event_id": "x-1", "resource": "/y"}
        r = c.post("/api/ingest", json={"events": [ev]}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
        assert r.status_code == 503 and "not stored" in r.json()["detail"]
        monkeypatch.setattr(svcmod.Service, "_after_ingest", real)
        rows = c.get("/api/events?limit=1000", headers=h).json()
        assert all(e["event_id"] != "x-1" for e in rows)
        assert c.get("/api/overview", headers=h).json()["events"] == before


def test_event_pagination_does_not_skip_equal_timestamps(env):
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        run_demo(c, h)
        allrows = c.get("/api/events?limit=1000", headers=h).json()
        seen, page = [], c.get("/api/events?limit=7", headers=h).json()
        while page:
            seen += [e["event_id"] for e in page]
            last = page[-1]
            page = c.get(f"/api/events?limit=7&before={last['ts']}&before_seq={last['ingest_seq']}", headers=h).json()
        assert seen == [e["event_id"] for e in allrows]


def test_incident_ids_survive_retention_restart_backup_and_restore(env):
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        run_demo(c, h)
        ids = sorted(i["id"] for i in c.get("/api/incidents", headers=h).json())
        assert ids
        c.post(f"/api/incidents/{ids[0]}/status", json={"status": "investigating"}, headers=h)
        out = c.post("/api/admin/retention", json={"days": 1}, headers=h).json()
        assert out["incident_events_kept"] > 0
        assert sorted(i["id"] for i in c.get("/api/incidents", headers=h).json()) == ids
        b = c.post("/api/admin/backup", headers=h).json()
        assert b["ok"] and b["audit_chain"] and "/" not in b["file"]
    backup = env / "backups" / b["file"]
    assert check_file(backup)["ok"]
    with TestClient(create_app(Settings())) as c:  # restart
        _, h = login(c)
        assert sorted(i["id"] for i in c.get("/api/incidents", headers=h).json()) == ids
        assert c.get(f"/api/incidents/{ids[0]}/history", headers=h).json()[-1]["to_status"] == "investigating"
    res = restore_file(backup, env / "kx.db")
    assert res["ok"] and res["previous_copy"]
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        assert sorted(i["id"] for i in c.get("/api/incidents", headers=h).json()) == ids


def test_tampered_backup_is_refused(env):
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        b = c.post("/api/admin/backup", headers=h).json()
    path = env / "backups" / b["file"]
    con = sqlite3.connect(path)
    con.execute("DROP TRIGGER IF EXISTS audit_no_update")
    con.execute("UPDATE audit_log SET actor='mallory' WHERE seq=1")
    con.commit()
    con.close()
    assert not check_file(path)["audit_chain"]
    with pytest.raises(RuntimeError, match="verification"):
        restore_file(path, env / "kx.db")


def test_openapi_export_and_docs_off_in_secure_mode(env, monkeypatch, capsys):
    out = env / "openapi.json"
    assert admin.main(["openapi", "--out", str(out)]) == 0
    spec = json.loads(out.read_text())
    assert "/api/incidents/{iid}/history" in spec["paths"] and "/api/admin/backup" in spec["paths"]
    monkeypatch.setenv("KX_MODE", "secure")
    with TestClient(create_app(Settings())) as c:
        assert c.get("/api/docs").status_code == 404 and c.get("/api/openapi.json").status_code == 404



def test_demo_and_live_data_never_share_a_store(env):
    """v1: a store with demo data refuses live ingest until an operator empties it; a store with live telemetry
    refuses demos and demo resets, so a simulated chain is never read as real and a demo reset never deletes
    real telemetry. The state survives a restart."""
    from datetime import datetime, timezone
    from kausalyx import admin
    ingest_h = {"x-kausalyx-ingest-token": "ingest-abc"}
    ev = {"event_id": "live-1", "timestamp": datetime.now(timezone.utc).isoformat(), "agent_id": "a", "workload_id": "w",
          "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read", "resource": "/x",
          "action": "read", "source": "test"}
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        run_demo(c, h)
        r = c.post("/api/ingest", json={"events": [ev]}, headers=ingest_h)
        assert r.status_code == 409 and "simulated" in r.json()["detail"]
    with TestClient(create_app(Settings())) as c:  # after a restart, read back from the database
        assert c.post("/api/ingest", json={"events": [ev]}, headers=ingest_h).status_code == 409
    assert admin.main(["clear-demo", "--yes"]) == 0
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        r = c.post("/api/ingest", json={"events": [ev]}, headers=ingest_h)
        assert r.status_code == 200 and r.json()["counts"]["accepted"] == 1
        for body in ({"scenario": "normal", "speed": 2000}, {"scenario": "normal", "speed": 2000, "reset": True}):
            r = c.post("/api/demo/run", json=body, headers=h)
            assert r.status_code == 409 and "live telemetry" in r.json()["detail"]
    assert admin.main(["clear-demo", "--yes"]) == 1  # refused: live events present


def test_store_kind_is_checked_under_the_write_lock(env):
    """Review finding: the API-level checks could pass before a concurrent request committed. Service.ingest and
    Service.reset re-check under the write lock, so even a caller that skips the API checks cannot mix demo and
    live events, and a reset never deletes live telemetry."""
    from datetime import datetime, timezone
    from kausalyx.service import Service, StoreMixError
    s = Service(Settings())
    ev = {"event_id": "live-lock-1", "timestamp": datetime.now(timezone.utc).isoformat(), "agent_id": "a",
          "workload_id": "w", "sandbox_id": "s", "host_id": "h", "category": "file", "event_type": "file_read",
          "resource": "/x", "action": "read", "source": "test"}
    assert s.ingest([ev])["counts"]["accepted"] == 1
    with pytest.raises(StoreMixError):
        s.ingest([{**ev, "event_id": "sim-1"}], simulated=True)
    with pytest.raises(StoreMixError):
        s.reset("tester")
    assert s.db.one("SELECT COUNT(*) n FROM events")["n"] == 1


def test_demo_reset_retires_incident_anchors(env):
    """Review finding: a re-run demo reuses event ids, so a kept anchor could hand a new incident an old id and
    its append-only history. Reset retires anchors; their ids stay reserved and new incidents get new ids."""
    with TestClient(create_app(Settings())) as c:
        _, h = login(c)
        first = {i["id"] for i in run_demo(c, h)["incidents"]}
        assert first
        r = c.post("/api/demo/run", json={"scenario": "coordinated_relay_file", "speed": 2000, "reset": True},
                   headers=h)
        assert r.status_code == 200
        for _ in range(200):
            o = c.get("/api/overview", headers=h).json()
            if not o["demo"]["running"]:
                break
            time.sleep(0.2)
        second = {i["id"] for i in o["incidents"]}
        assert second and not (first & second)
