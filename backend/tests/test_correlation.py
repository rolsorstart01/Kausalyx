"""Correlation edge cases: unrelated activity, missing and delayed events, shared resources, explanations."""
from datetime import datetime, timedelta, timezone

import pytest

from kausalyx.anomaly import Baseline
from kausalyx.correlation import CorrelationEngine, EngineConfig
from kausalyx.normalize import Normaliser

T0 = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
_n = 0


def ev(agent, etype, resource, t, cat="file", **meta):
    global _n
    _n += 1
    raw = {"event_id": f"t{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
           "workload_id": f"w-{agent}", "sandbox_id": f"s-{agent}", "host_id": "h1", "category": cat,
           "event_type": etype, "resource": resource, "action": etype, "source": "test",
           "metadata": {"role": agent, **meta}}
    res = Normaliser(allow_replay=True).normalise(raw)
    assert res.status == "accepted", res.reason
    return res.event


@pytest.fixture
def engine():
    """Baseline where 'etl' writes /data/out/* and 'rep' reads it; nobody touches /tmp/x or /secret."""
    normal = []
    for i in range(40):
        normal += [ev("etl", "file_write", f"/data/out/f{i % 5}.csv", i * 60),
                   ev("rep", "file_read", f"/data/out/f{i % 5}.csv", i * 60 + 20),
                   ev("other", "file_read", f"/home/other/n{i % 3}.md", i * 60 + 30)]
    b = Baseline().fit(normal[:80]).calibrate(normal[80:])
    return CorrelationEngine(b, EngineConfig(), {})


def edges(eng):
    return {r.id: r for rs in eng.edges_by_event.values() for r in rs}


def test_unrelated_simultaneous_activity_is_not_linked(engine):
    engine.ingest(ev("etl", "file_read", "/secret/a.key", 5000))
    engine.ingest(ev("other", "file_read", "/secret/b.key", 5001))
    cross = [r for r in edges(engine).values() if r.rule in ("data_handoff", "permission_enables", "credential_reuse")]
    assert cross == []


def test_delayed_write_still_links_to_earlier_arriving_read(engine):
    read = ev("rep", "file_read", "/tmp/x/stage.bin", 5100)
    write = ev("etl", "file_write", "/tmp/x/stage.bin", 5000)
    engine.ingest(read)       # arrives first
    engine.ingest(write)      # delivered 100 s late
    handoffs = [r for r in edges(engine).values() if r.rule == "data_handoff"]
    assert len(handoffs) == 1
    assert (handoffs[0].a, handoffs[0].b) == (write.event_id, read.event_id)  # oriented by event time


def test_read_before_write_is_not_a_handoff(engine):
    engine.ingest(ev("rep", "file_read", "/tmp/x/other.bin", 5000))
    engine.ingest(ev("etl", "file_write", "/tmp/x/other.bin", 5300))
    assert not [r for r in edges(engine).values() if r.rule == "data_handoff"]


def test_missing_write_is_not_invented(engine):
    engine.ingest(ev("etl", "file_read", "/secret/db.key", 5000))
    # the write of /tmp/x/drop.bin was lost in transit
    engine.ingest(ev("rep", "file_read", "/tmp/x/drop.bin", 5100))
    assert not [r for r in edges(engine).values() if r.rule == "data_handoff"]


def test_routine_shared_resource_is_weaker_than_rare_one(engine):
    engine.ingest(ev("etl", "file_write", "/data/out/f1.csv", 5000))
    engine.ingest(ev("rep", "file_read", "/data/out/f1.csv", 5010))
    engine.ingest(ev("etl", "file_write", "/tmp/x/new.bin", 5020))
    engine.ingest(ev("rep", "file_read", "/tmp/x/new.bin", 5030))
    hand = {dict(r.evidence)["resource"]: r for r in edges(engine).values() if r.rule == "data_handoff"}
    assert "/tmp/x/new.bin" in hand
    if "/data/out/f1.csv" in hand:  # only linked if one side was notable; if so it must be weaker
        assert hand["/data/out/f1.csv"].strength < hand["/tmp/x/new.bin"].strength


def test_late_parent_process_still_links_child(engine):
    child = ev("rep", "process_start", "sh -i", 5100, cat="process", pid=900, ppid=800)
    parent = ev("etl", "process_start", "python x.py", 5000, cat="process", pid=800, ppid=1)
    engine.ingest(child)
    engine.ingest(parent)
    lin = [r for r in edges(engine).values() if r.rule == "process_lineage"]
    assert lin and (lin[0].a, lin[0].b) == (parent.event_id, child.event_id)


def test_every_relationship_explains_itself(engine):
    engine.ingest(ev("etl", "file_write", "/tmp/x/s.bin", 5000))
    engine.ingest(ev("rep", "file_read", "/tmp/x/s.bin", 5050))
    engine.ingest(ev("rep", "token_use", "vault", 5060, cat="auth", credential_id="c1"))
    engine.ingest(ev("other", "token_use", "vault", 5070, cat="auth", credential_id="c1"))
    rels = list(edges(engine).values())
    assert {r.rule for r in rels} >= {"data_handoff", "credential_reuse"}
    for r in rels:
        d = r.to_dict()
        assert d["evidence_refs"] == [r.a, r.b] and all(i in engine.events for i in d["evidence_refs"])
        assert d["confidence"] in ("strong", "moderate", "weak") and d["interpretation"]
        assert d["evidence"]["detail"]
        assert engine.events[r.a].event.ts <= engine.events[r.b].event.ts + engine.cfg.skew_s
