"""v1 correctness regressions: restart consistency, duplicate idempotence, temporal direction and strength.

Each test names the defect it guards (docs/v1/BASELINE_AUDIT.md section 4).
"""
import random
from datetime import datetime, timedelta, timezone

import pytest

from kausalyx import normalize, simulator
from kausalyx.config import Settings
from kausalyx.correlation import CorrelationEngine, EngineConfig
from kausalyx.normalize import Normaliser
from kausalyx.service import Service
from kausalyx.training import load_or_train

T0 = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
_n = 0


def ev(agent, etype, resource, t, cat="file", host="h1", sandbox=None, **meta):
    global _n
    _n += 1
    raw = {"event_id": f"c{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
           "workload_id": f"w-{agent}", "sandbox_id": sandbox or f"s-{agent}", "host_id": host, "category": cat,
           "event_type": etype, "resource": resource, "action": etype, "source": "test",
           "metadata": {"role": agent, **meta}}
    res = Normaliser(allow_replay=True).normalise(raw)
    assert res.status == "accepted", res.reason
    return res.event


@pytest.fixture()
def engine():
    return CorrelationEngine(load_or_train(), EngineConfig())


@pytest.fixture()
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("KX_MODE", "dev")
    monkeypatch.setenv("KX_DB_PATH", str(tmp_path / "kx.db"))
    monkeypatch.setenv("KX_JWT_SECRET", "s" * 40)
    monkeypatch.setenv("KX_ALLOW_FUTURE_TIMESTAMPS", "1")
    return Settings()


def _late_delivery(raws, seed=3, p=0.3, max_shift=40):
    """Deliver about 30 % of events up to 40 positions late (out-of-order arrival)."""
    rng = random.Random(seed)
    keyed = [(i + (rng.randint(5, max_shift) if rng.random() < p else 0), i, r) for i, r in enumerate(raws)]
    return [r for _, _, r in sorted(keyed)]


def _incident_map(svc):
    return {i.id: sorted(i.event_ids) for i in svc.pipeline.incidents.values()}


# ------------------------------------------------------------------ D1 restart consistency
def test_restart_rebuilds_identical_incidents_after_late_arrivals(settings):
    run = simulator.build("coordinated_relay_file", seed=11, duration=1800.0)
    svc = Service(settings)
    for raw in _late_delivery(run.raw):
        svc.ingest([raw], simulated=True)
    live = _incident_map(svc)
    assert live, "the scenario should raise at least one incident"
    clusters_live = {c.id: sorted(c.events) for c in svc.pipeline.engine.clusters.values()}
    restarted = Service(settings)
    assert _incident_map(restarted) == live
    assert {c.id: sorted(c.events) for c in restarted.pipeline.engine.clusters.values()} == clusters_live


def test_events_are_replayed_in_arrival_order(settings):
    svc = Service(settings)
    late = simulator.build("normal", seed=2, duration=600.0).raw
    order = [r["event_id"] for r in reversed(late)]
    for raw in reversed(late):
        svc.ingest([raw], simulated=True)
    assert [b["event_id"] for b in svc.db.iter_events() if b["event_id"] in set(order)] == order


# ------------------------------------------------------------------ D6 duplicates
def test_resent_event_is_a_duplicate_after_memory_eviction(settings, monkeypatch):
    monkeypatch.setattr(normalize, "DEDUP_MEMORY", 5)
    svc = Service(settings)
    raws = simulator.build("normal", seed=4, duration=900.0).raw
    for raw in raws[:30]:
        svc.ingest([raw], simulated=True)
    n_events = len(svc.pipeline.engine.events)
    again = svc.ingest([raws[0]], simulated=True)  # long evicted from the 5-entry memory
    assert again["counts"]["duplicate"] == 1 and again["counts"]["accepted"] == 0
    assert len(svc.pipeline.engine.events) == n_events


def test_resent_event_is_a_duplicate_after_restart(settings):
    svc = Service(settings)
    raws = simulator.build("normal", seed=5, duration=600.0).raw
    for raw in raws[:20]:
        svc.ingest([raw], simulated=True)
    restarted = Service(settings)
    out = restarted.ingest([dict(raws[3])], simulated=True)
    assert out["counts"]["duplicate"] == 1


def test_identical_content_under_a_new_id_is_a_duplicate_after_restart(settings):
    svc = Service(settings)
    raw = simulator.build("normal", seed=6, duration=600.0).raw[0]
    svc.ingest([raw], simulated=True)
    restarted = Service(settings)
    out = restarted.ingest([dict(raw, event_id="brand-new-id-1")], simulated=True)
    assert out["counts"]["duplicate"] == 1


def test_engine_ingest_is_idempotent(engine):
    a = ev("a", "file_write", "/shared/x.bin", 0)
    b = ev("b", "file_read", "/shared/x.bin", 30)
    engine.ingest(a)
    _, rels, _ = engine.ingest(b)
    assert rels
    before = (len(engine.idx_resource["file:/shared/x.bin"]), list(engine.recent_tokens["b"]))
    _, rels2, _ = engine.ingest(b)
    assert rels2 == []
    assert (len(engine.idx_resource["file:/shared/x.bin"]), list(engine.recent_tokens["b"])) == before


# ------------------------------------------------------------------ D3/D4/D5 direction and strength
def _all_edges(engine):
    seen = {}
    for c in engine.clusters.values():
        seen.update(c.edges)
    return list(seen.values())


def test_symmetric_rules_point_forward_in_event_time_whatever_the_arrival(engine):
    # credential reuse: the later event arrives first
    engine.ingest(ev("b", "token_use", "svc", 105, cat="auth", host="h2", credential_id="cred-zz"))
    engine.ingest(ev("a", "token_use", "svc", 100, cat="auth", credential_id="cred-zz"))
    for r in _all_edges(engine):
        assert engine.events[r.b].ts >= engine.events[r.a].ts, r.id


def test_negative_gap_is_never_stronger_than_the_same_positive_gap():
    from kausalyx.correlation import _decay
    for dt in (1.0, 10.0, 29.0):
        assert _decay(-dt, 600.0) == _decay(dt, 600.0) < 1.0


def test_directional_edge_within_skew_is_marked_order_uncertain(engine):
    # writer's clock (h2) is 12 s ahead: the read is stamped before the write
    engine.ingest(ev("b", "file_read", "/shared/drop/.p1", 100, host="h1"))
    _, rels, _ = engine.ingest(ev("a", "file_write", "/shared/drop/.p1", 112, host="h2"))
    hand = [r for r in rels if r.rule == "data_handoff"]
    if hand:  # kept only if the read is notable/novel enough; when kept it must say the order is uncertain
        ev_ = dict(hand[0].evidence)
        assert ev_["order_uncertain"] is True and ev_["dt_seconds"] < 0


def test_directional_edge_beyond_skew_is_refused(engine):
    engine.ingest(ev("b", "file_read", "/shared/drop/.p2", 100, host="h1"))
    _, rels, _ = engine.ingest(ev("a", "file_write", "/shared/drop/.p2", 200, host="h2"))
    assert not [r for r in rels if r.rule == "data_handoff"]


def test_process_lineage_edge_points_forward_and_names_the_parent(engine):
    # The child's process start is recorded first; a later event of the parent process arrives afterwards.
    child = ev("b", "process_start", "/bin/sh -i", 100, sandbox="s-b", pid=900, ppid=500)
    engine.ingest(child)
    parent = ev("a", "net_connect", "198.51.100.9:443", 160, cat="network", sandbox="s-a", pid=500, bytes_out=10)
    _, rels, _ = engine.ingest(parent)
    lin = [r for r in rels if r.rule == "process_lineage"]
    assert lin
    r = lin[0]
    assert engine.events[r.b].ts >= engine.events[r.a].ts
    assert dict(r.evidence)["parent_event"] == parent.event_id and dict(r.evidence)["child_event"] == child.event_id
