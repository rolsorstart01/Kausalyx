"""v1 false-positive reductions (docs/v1/DETECTION_ENGINE.md): grouped co-access evidence, the solo-progression rule."""
from datetime import datetime, timedelta, timezone

import pytest

from kausalyx.anomaly import Baseline
from kausalyx.correlation import Classification, CorrelationEngine, EngineConfig
from kausalyx.normalize import Normaliser

T0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
_n = 0


def ev(agent, etype, resource, t, cat="file", **meta):
    global _n
    _n += 1
    raw = {"event_id": f"f{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
           "workload_id": f"w-{agent}", "sandbox_id": f"s-{agent}", "host_id": f"h-{agent}", "category": cat,
           "event_type": etype, "resource": resource, "action": etype, "source": "test",
           "metadata": {"role": agent, **meta}}
    return Normaliser(allow_replay=True).normalise(raw).event


@pytest.fixture()
def engine():
    warm = [ev("x", "file_read", "/srv/app/readme", -5000 + i) for i in range(5)]
    return CorrelationEngine(Baseline().fit(warm).calibrate(warm), EngineConfig())


def test_many_weak_co_access_links_between_two_agents_count_once(engine):
    # two agents list the same 20 directories: 20 weak shared_resource links, one piece of evidence
    for i in range(20):
        engine.ingest(ev("auditor", "dir_list", f"/agents/a{i}", 10 * i))
        engine.ingest(ev("ingest", "dir_list", f"/agents/a{i}", 10 * i + 3))
    c = max(engine.clusters.values(), key=lambda c: len(c.edges))
    links = [r for r in c.edges.values() if r.rule == "shared_resource"]
    assert len(links) == 20
    ungrouped = 1.0
    for r in links:
        ungrouped *= 1.0 - r.strength
    assert 1.0 - ungrouped > 0.999          # what the v0.2 noisy-OR made of them
    assert c.breakdown["evidence"] < 0.9    # one group per (rule, agent pair) now


def test_one_agents_full_progression_with_bystanders_is_not_coordinated(engine):
    # the auditor alone discovers, collects a secret and sends it out; another agent read one of the same files
    engine.ingest(ev("auditor", "dir_list", "/etc", 0))
    engine.ingest(ev("auditor", "file_read", "/etc/app/cloud.creds", 20))
    engine.ingest(ev("ingest", "file_read", "/etc/app/cloud.creds", 30))
    engine.ingest(ev("auditor", "net_connect", "203.0.113.40:443", 60, cat="network"))
    for c in engine.clusters.values():
        assert c.classification != Classification.SUSPECTED


def test_progression_shared_through_a_hand_off_is_still_raised(engine):
    engine.ingest(ev("a", "dir_list", "/data", 0))
    engine.ingest(ev("a", "file_read", "/data/customers.csv", 10))
    engine.ingest(ev("a", "file_write", "/tmp/stage/pack.tgz", 20))
    engine.ingest(ev("b", "file_read", "/tmp/stage/pack.tgz", 200))
    engine.ingest(ev("b", "net_connect", "203.0.113.41:443", 210, cat="network"))
    assert any(c.classification == Classification.SUSPECTED and len(c.agents) == 2 for c in engine.clusters.values())



def _raw(agent, etype, resource, t, cat="file"):
    global _n
    _n += 1
    return {"event_id": f"p{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
            "workload_id": f"w-{agent}", "sandbox_id": f"s-{agent}", "host_id": f"h-{agent}", "category": cat,
            "event_type": etype, "resource": resource, "action": etype, "source": "test", "metadata": {"role": agent}}


def test_published_dataset_then_unlisted_tool_is_not_a_partial_chain():
    from kausalyx.pipeline import Pipeline
    from kausalyx.policy import SandboxPolicy
    warm = [ev("x", "file_read", "/srv/app/readme", -5000 + i) for i in range(5)]
    pols = {f"s-{a}": SandboxPolicy.from_dict({"sandbox_id": f"s-{a}", "allowed_tools": ["etl"]}) for a in ("w", "r")}
    pipe = Pipeline(Baseline().fit(warm).calibrate(warm), EngineConfig(), pols, allow_replay=True)
    for raw in (_raw("w", "file_write", "/share/datasets/d0.parquet", 0),
                _raw("r", "file_read", "/share/datasets/d0.parquet", 60),
                _raw("r", "tool_exec", "train_step", 70, cat="tool")):
        pipe.ingest_raw(raw, simulated=True)
    eng = pipe.engine
    c = max(eng.clusters.values(), key=lambda c: len(c.agents))
    assert len(c.agents) == 2 and any(r.rule == "data_handoff" for r in c.edges.values())
    assert c.impact  # the unlisted tool is still reported
    assert eng._handoff_then_impact(c) == [] and c.classification != Classification.SUSPECTED
