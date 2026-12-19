"""Unit tests for telemetry validation, integrity, correlation and the incident ladder."""
from datetime import datetime, timezone

import pytest

from kausalyx import integrity, simulator as sim
from kausalyx.analyst import AnalystOutput, Connection, DeterministicAnalyst, validate_against
from kausalyx.graph import build_graph
from kausalyx.normalize import Normaliser
from kausalyx.pipeline import Pipeline
from kausalyx.policy import SandboxPolicy, is_external
from kausalyx.reconstruct import reconstruct
from kausalyx.training import load_or_train

KEY = b"test-key"
POLICIES = {p["sandbox_id"]: SandboxPolicy.from_dict(p) for p in sim.DEFAULT_POLICIES}


def raw_event(**kw):
    base = {"event_id": "e-1", "timestamp": datetime.now(timezone.utc).isoformat(), "agent_id": "a1",
            "workload_id": "w1", "sandbox_id": "s1", "host_id": "h1", "category": "file", "event_type": "file_read",
            "resource": "/tmp/x", "action": "read", "source": "src", "metadata": {}}
    return base | kw


@pytest.fixture(scope="module")
def baseline():
    return load_or_train()


def run(baseline, scenario, seed=2000):
    r = sim.build(scenario, seed, key=KEY)
    p = Pipeline(baseline, policies=POLICIES, collector_keys={sim.SIM_SOURCE: KEY}, allow_replay=True)
    for raw in r.raw:
        p.ingest_raw(raw, simulated=True)
    return r, p


def test_rejects_invalid_events_and_reads_naive_timestamps_as_utc():
    n = Normaliser(allow_replay=True)
    assert n.normalise(raw_event(category="bogus")).status == "rejected"
    assert n.normalise(raw_event(event_id="bad id!")).status == "rejected"
    assert n.normalise(raw_event(timestamp="not a time")).status == "rejected"
    ev = n.normalise(raw_event(timestamp="2026-01-01T00:00:00")).event
    assert ev.timestamp.utcoffset().total_seconds() == 0


def test_rejects_future_timestamps_outside_replay():
    assert Normaliser().normalise(raw_event(timestamp="2099-01-01T00:00:00+00:00")).status == "rejected"


def test_dedup_by_id_and_content():
    n = Normaliser()
    ts = datetime.now(timezone.utc).isoformat()  # fixed: a fresh now() per call made content differ (flaky)
    assert n.normalise(raw_event(timestamp=ts)).status == "accepted"
    assert n.normalise(raw_event(timestamp=ts)).status == "duplicate"
    assert n.normalise(raw_event(event_id="e-2", timestamp=ts)).status == "duplicate"  # same content, new id


def test_wire_cannot_set_trusted_fields():
    ev = Normaliser().normalise(raw_event(integrity="verified", simulated=True)).event
    assert ev.integrity.value == "unsigned" and ev.simulated is False


def test_signature_verified_and_tamper_detected():
    n = Normaliser({"src": KEY})
    good = raw_event()
    good["signature"] = integrity.sign(good, KEY)
    assert n.normalise(good).event.integrity.value == "verified"
    bad = dict(good, event_id="e-9", resource="/tmp/changed")
    assert n.normalise(bad).event.integrity.value == "invalid"


def test_sequence_gap_creates_meta_event():
    n = Normaliser(allow_replay=True)
    meta = {"collector_instance": "c1"}
    n.normalise(raw_event(event_id="e-1", metadata={**meta, "seq": 1}))
    res = n.normalise(raw_event(event_id="e-5", resource="/tmp/y", metadata={**meta, "seq": 5}))
    assert any(d.event_type == "telemetry_gap" for d in res.derived)


def test_documentation_ranges_count_as_external():
    assert is_external("203.0.113.9:443") and not is_external("10.0.0.1:443")


def test_normal_fleet_raises_no_incident(baseline):
    _, p = run(baseline, "normal")
    assert p.incidents == {}


def test_coordinated_relay_is_linked_but_no_single_event_is_high(baseline):
    r, p = run(baseline, "coordinated_relay_file")
    assert len(p.incidents) == 1
    inc = next(iter(p.incidents.values()))
    assert inc.classification == "suspected_coordinated_incident"
    assert set(r.malicious_ids) <= inc.event_ids
    assert max(p.engine.events[m].severity for m in r.malicious_ids).label not in ("high", "critical")


def test_benign_coincidence_is_not_an_incident(baseline):
    _, p = run(baseline, "benign_coincidence")
    assert p.incidents == {}


def test_every_graph_edge_has_evidence(baseline):
    _, p = run(baseline, "coordinated_relay_credential")
    inc = next(iter(p.incidents.values()))
    g = build_graph(p.engine, inc.event_ids)
    assert g["edges"] and all(e.get("evidence_events") for e in g["edges"])


def test_reconstruction_tags_every_statement(baseline):
    _, p = run(baseline, "coordinated_relay_permission")
    inc = next(iter(p.incidents.values()))
    recon = reconstruct(p.engine, inc.event_ids, inc.id)
    kinds = {s["kind"] for s in recon["statements"]}
    assert kinds <= {"observed", "link", "hypothesis", "unknown"}
    assert recon["classification"] != "confirmed_security_incident"  # never without a human


def test_analyst_output_cannot_cite_invented_ids(baseline):
    _, p = run(baseline, "coordinated_relay_file")
    inc = next(iter(p.incidents.values()))
    recon = reconstruct(p.engine, inc.event_ids, inc.id)
    assert validate_against(DeterministicAnalyst().analyse(recon), recon) == []
    fake = AnalystOutput(summary="x", timeline_summary="x", cited_event_ids=["evt-made-up"],
                         connections=[Connection(relationship_id="rel-made-up", explanation="x")])
    assert len(validate_against(fake, recon)) == 2


def test_late_event_fills_a_reported_gap_instead_of_counting_as_loss():
    n = Normaliser(allow_replay=True)
    meta = {"collector_instance": "c-1", "seq": 1}
    n.normalise(raw_event(event_id="s-1", metadata=meta))
    gap = n.normalise(raw_event(event_id="s-4", resource="/tmp/a", metadata={**meta, "seq": 4}))
    assert any(d.event_type == "telemetry_gap" for d in gap.derived)
    late = n.normalise(raw_event(event_id="s-2", resource="/tmp/b", metadata={**meta, "seq": 2}))
    assert late.status == "accepted" and not late.derived       # no second gap, no false loss
    st = next(iter(n.sequences.streams.values()))
    assert st.late_filled == 1 and st.outstanding == [3]
