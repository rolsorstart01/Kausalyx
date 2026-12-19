"""v1 reconstruction: evidence classes, graph/timeline agreement, completeness, ten-section explanation."""
from datetime import datetime, timedelta, timezone

import pytest

from kausalyx.anomaly import Baseline
from kausalyx.correlation import CorrelationEngine, EngineConfig
from kausalyx.graph import build_graph
from kausalyx.normalize import Normaliser
from kausalyx.reconstruct import reconstruct

T0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
_n = 0
SECTIONS = ["incident_summary", "suspected_behaviour", "agents_involved", "event_sequence", "key_relationships",
            "supporting_evidence", "alternative_benign_explanations", "missing_evidence", "confidence",
            "recommended_investigation_steps"]
LABELS = {"observed", "correlated", "inferred", "suspected", "unverified"}


def ev(agent, etype, resource, t, cat="file", **meta):
    global _n
    _n += 1
    raw = {"event_id": f"r{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
           "workload_id": f"w-{agent}", "sandbox_id": f"s-{agent}", "host_id": f"h-{agent}", "category": cat,
           "event_type": etype, "resource": resource, "action": etype, "source": "test",
           "metadata": {"role": agent, **meta}}
    return Normaliser(allow_replay=True).normalise(raw).event


@pytest.fixture()
def chain():
    warm = [ev("x", "file_read", "/srv/app/readme", -5000 + i) for i in range(5)]
    eng = CorrelationEngine(Baseline().fit(warm).calibrate(warm), EngineConfig())
    evs = [ev("a", "dir_list", "/data", 0), ev("a", "file_read", "/data/customers.csv", 10),
           ev("a", "file_write", "/tmp/stage/pack.tgz", 20), ev("b", "net_connect", "203.0.113.41:443", 300, cat="network"),
           ev("b", "file_read", "/tmp/stage/pack.tgz", 200)]  # the read arrives after the connection: late
    for e in evs:
        eng.ingest(e)
    c = max(eng.clusters.values(), key=lambda c: len(c.agents))
    return eng, c


def test_graph_and_timeline_agree(chain):
    eng, c = chain
    rec, g = reconstruct(eng, c.events, "KX-1"), build_graph(eng, c.events)
    nodes = {n["event_id"] for n in g["nodes"] if n["kind"] == "event"}
    assert nodes == {t["event_id"] for t in rec["timeline"]}
    ids = {n["id"] for n in g["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    corr = [e for e in g["edges"] if e.get("correlation")]
    assert {e["relationship_id"] for e in corr} == {r["id"] for r in rec["relationships"]}
    for e in corr:  # every correlation edge says why it exists, when, and how strong
        assert e["evidence_class"] in {"observed", "correlated", "inferred"} and e["explanation"]
        assert e["source_ts"] <= e["target_ts"] or e["order_uncertain"]
        assert e["evidence_events"] and 0 < e["confidence"] <= 1


def test_identity_links_are_observed_and_statistical_links_are_not(chain):
    eng, c = chain
    rels = {r.rule: r.to_dict() for r in c.edges.values()}
    assert rels["data_handoff"]["evidence_class"] == "observed"
    for r in c.edges.values():
        if r.basis == "inferred":
            assert r.to_dict()["evidence_class"] == "inferred"


def test_late_arrival_is_flagged_and_lowers_completeness(chain):
    eng, c = chain
    rec = reconstruct(eng, c.events, "KX-1")
    late = [t for t in rec["timeline"] if t["late"]]
    assert [(t["event_type"], t["late_by_s"]) for t in late] == [("file_read", 100.0)]
    comp = rec["completeness"]
    assert comp["rating"] == "partial" and any("arrived more than" in r for r in comp["reasons"])
    assert "probability" in comp["note"]


def test_ten_section_explanation_with_labels(chain):
    eng, c = chain
    ex = reconstruct(eng, c.events, "KX-1")["explanation"]
    assert list(ex) == SECTIONS
    for k in SECTIONS:
        items = ex[k] if isinstance(ex[k], list) else [ex[k]]
        for it in items:
            if "label" in it:
                assert it["label"] in LABELS
    assert ex["confidence"]["level"] in {"high", "medium", "low"}
    assert "not a probability" in ex["confidence"]["text"]
    assert any("data_handoff" in a["text"] for a in ex["alternative_benign_explanations"])
    assert any(r["label"] == "observed" and r["rule"] == "data_handoff" for r in ex["key_relationships"])
    assert any("intent" in m["text"] for m in ex["missing_evidence"])


def test_completeness_names_collector_limitations():
    from kausalyx.reconstruct import completeness
    warm = [ev("x", "file_read", "/srv/app/readme", -5000 + i) for i in range(5)]
    eng = CorrelationEngine(Baseline().fit(warm).calibrate(warm), EngineConfig())
    se, _, _ = eng.ingest(ev("a", "file_read", "/data/x", 0))
    comp = completeness(eng, [se], None, [{"instance": "hw1", "host_id": "h-a",
                                           "capabilities": {"dns_query": "not observed (no portable source)"}}])
    assert comp["rating"] == "partial" and comp["collector_limitations"][0]["capability"] == "dns_query"
