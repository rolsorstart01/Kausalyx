"""v1 telemetry integrity: event age, sequence replay, body size limit, bounded rate tables, collector health."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from kausalyx import integrity
from kausalyx.api import RATE_TABLE_MAX, create_app
from kausalyx.config import Settings
from kausalyx.normalize import Normaliser

KEY = b"k" * 32


def raw(seq, eid, age_s=0.0, inst="hw@h1:1:abcd", sign=True):
    r = {"event_id": eid, "timestamp": (datetime.now(timezone.utc) - timedelta(seconds=age_s)).isoformat(),
         "agent_id": "a", "workload_id": "w", "sandbox_id": "s", "host_id": "h1", "category": "file",
         "event_type": "file_read", "resource": f"/x/{eid}", "action": "read", "source": "hostwatch",
         "metadata": {"collector_instance": inst, "seq": seq}}
    if sign:
        r["signature"] = integrity.sign(r, KEY)
    return r


def test_events_older_than_the_limit_are_refused():
    n = Normaliser({"hostwatch": KEY}, max_age_s=3600)
    assert n.normalise(raw(1, "e1", age_s=60)).status == "accepted"
    res = n.normalise(raw(2, "e2", age_s=7200))
    assert res.status == "rejected" and "KX_MAX_EVENT_AGE_S" in res.reason


def test_signed_record_replayed_under_a_new_id_is_refused():
    n = Normaliser({"hostwatch": KEY})
    for i in range(1, 4):
        assert n.normalise(raw(i, f"e{i}")).status == "accepted"
    assert n.normalise(raw(2, "e2")).status == "duplicate"       # collector retry: same id
    res = n.normalise(raw(2, "e2-forged"))                         # same number, new id
    assert res.status == "rejected" and "replay" in res.reason
    assert n.normalise(raw(6, "e6")).status == "accepted"           # gap 4-5
    assert n.normalise(raw(5, "e5")).status == "accepted"           # a late fill is not a replay
    assert n.normalise(raw(1, "u1", sign=False)).status == "accepted"  # unsigned: not authenticated anyway


@pytest.fixture()
def client(tmp_path, monkeypatch):
    for k, v in {"KX_DB_PATH": str(tmp_path / "kx.db"), "KX_ADMIN_PASSWORD": "admin-pass-123",
                 "KX_JWT_SECRET": "t" * 40, "KX_INGEST_TOKEN": "ingest-abc", "KX_MAX_BODY_BYTES": "20000",
                 "KX_COLLECTOR_KEYS": f"hostwatch={KEY.decode()}", "KX_ANALYST_MODEL": ""}.items():
        monkeypatch.setenv(k, v)
    with TestClient(create_app(Settings())) as c:
        yield c


def test_oversized_bodies_get_413(client):
    big = {"events": [raw(i, f"b{i}") for i in range(1, 200)]}
    r = client.post("/api/ingest", json=big, headers={"x-kausalyx-ingest-token": "ingest-abc"})
    assert r.status_code == 413 and "KX_MAX_BODY_BYTES" in r.json()["detail"]

    def chunks():
        for _ in range(30):
            yield b" " * 1000
    r = client.post("/api/ingest", content=chunks(), headers={"x-kausalyx-ingest-token": "ingest-abc",
                                                              "content-type": "application/json"})
    assert r.status_code == 413
    ok = client.post("/api/ingest", json={"events": [raw(1, "small")]}, headers={"x-kausalyx-ingest-token": "ingest-abc"})
    assert ok.status_code == 200


def test_replay_refusal_survives_a_restart(tmp_path, monkeypatch):
    for k, v in {"KX_DB_PATH": str(tmp_path / "kx.db"), "KX_ADMIN_PASSWORD": "admin-pass-123",
                 "KX_JWT_SECRET": "t" * 40, "KX_INGEST_TOKEN": "ingest-abc",
                 "KX_COLLECTOR_KEYS": f"hostwatch={KEY.decode()}", "KX_ANALYST_MODEL": ""}.items():
        monkeypatch.setenv(k, v)
    h = {"x-kausalyx-ingest-token": "ingest-abc"}
    with TestClient(create_app(Settings())) as c:
        assert c.post("/api/ingest", json={"events": [raw(1, "r1"), raw(2, "r2")]}, headers=h).json()["counts"]["accepted"] == 2
    with TestClient(create_app(Settings())) as c:
        out = c.post("/api/ingest", json={"events": [raw(2, "r2-new-id")]}, headers=h).json()
        assert out["counts"]["rejected"] == 1 and "replay" in out["reasons"][0]


def test_rate_tables_are_bounded():
    from collections import defaultdict, deque

    import kausalyx.api as api
    assert RATE_TABLE_MAX >= 1000
    table: dict = defaultdict(deque)
    old = api.RATE_TABLE_MAX
    api.RATE_TABLE_MAX = 50
    try:
        for i in range(500):
            api.rate_window(table, f"ip:{i}").append(0.0)  # stale hits: dropped once the table is over the cap
        assert len(table) <= 51
    finally:
        api.RATE_TABLE_MAX = old


def test_collector_instance_has_a_start_nonce_and_emitter_reports_delivery_state():
    from kausalyx.hostwatch import HostWatch, http_emitter
    a = HostWatch(["x=never-matches"], [], [], lambda r: None, None)
    b = HostWatch(["x=never-matches"], [], [], lambda r: None, None)
    assert a.instance != b.instance  # same pid, different stream
    emit = http_emitter("http://127.0.0.1:9", "tok", batch=1)
    emit({"event_type": "file_read"})
    st = emit.state
    assert st["connected"] is False and st["delivery_failures"] == 1 and st["queue_depth"] == 1
    assert "tok" not in str(st) and "127.0.0.1" not in str(st)
