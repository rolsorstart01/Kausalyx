"""Correlation edge cases: unrelated activity, missing and delayed events, shared resources, explanations."""
from datetime import datetime, timedelta, timezone

import pytest

from kausalyx.anomaly import Baseline
from kausalyx.correlation import CorrelationEngine, EngineConfig
from kausalyx.normalize import Normaliser

T0 = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
_n = 0


def ev(agent, etype, resource, t, cat="file", host="h1", **meta):
    global _n
    _n += 1
    raw = {"event_id": f"t{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
           "workload_id": f"w-{agent}", "sandbox_id": f"s-{agent}", "host_id": host, "category": cat,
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


# --- delayed delivery, sequence integrity, coordinated-but-benign activity ---

from kausalyx.sequence import SequenceLedger  # noqa: E402


def test_sequence_ledger_reconciles_late_events_instead_of_reporting_loss():
    led = SequenceLedger()
    assert led.observe("c/1", 1) == ("in_order", 0)
    assert led.observe("c/1", 5) == ("gap", 3)
    assert led.missing_between("c/1", 1, 5)
    assert led.observe("c/1", 3) == ("late_fill", 0)
    assert led.observe("c/1", 3) == ("stale", 0)       # duplicate
    led.observe("c/1", 2), led.observe("c/1", 4)
    assert not led.missing_between("c/1", 1, 5)        # gap fully filled by late arrivals
    assert led.streams["c/1"].late_filled == 3


def test_out_of_order_event_is_scored_without_a_wrong_previous_action(engine):
    s = engine.baseline.score_stream()
    s.score(ev("etl", "file_write", "/data/out/f1.csv", 5000))
    s.score(ev("etl", "file_write", "/data/out/f2.csv", 5100))
    before = s.unknown_context
    s.score(ev("etl", "file_write", "/data/out/f3.csv", 5050))  # arrives after a newer event
    assert s.unknown_context == before + 1


def test_credential_shared_in_baseline_is_weak_evidence():
    normal = []
    for i in range(30):
        normal += [ev("svc", "token_use", "db", i * 60, cat="auth", credential_id="shared-ro"),
                   ev("rep", "token_use", "db", i * 60 + 10, cat="auth", credential_id="shared-ro")]
    b = Baseline().fit(normal[:40]).calibrate(normal[40:])
    assert b.credential_shared_normally("shared-ro", "svc", "rep")
    eng = CorrelationEngine(b, EngineConfig(), {})
    eng.ingest(ev("svc", "token_use", "db", 9000, cat="auth", credential_id="shared-ro"))
    eng.ingest(ev("rep", "token_use", "db", 9010, cat="auth", credential_id="shared-ro"))
    eng.ingest(ev("svc", "token_use", "db", 9100, cat="auth", credential_id="stolen"))
    eng.ingest(ev("rep", "token_use", "db", 9110, cat="auth", credential_id="stolen"))
    reuse = {dict(r.evidence)["credential_id"]: r for r in edges(eng).values() if r.rule == "credential_reuse"}
    assert dict(reuse["shared-ro"].evidence)["shared_in_baseline"]
    assert reuse["shared-ro"].strength < reuse["stolen"].strength


def test_slow_handoff_past_the_statistical_window_is_still_linked(engine):
    w = ev("etl", "file_write", "/tmp/x/slow.bin", 5000)
    r = ev("rep", "file_read", "/tmp/x/slow.bin", 5000 + 3600)   # 1 h later, 4x window_s
    engine.ingest(w)
    for i in range(20):   # unrelated traffic in between advances the engine clock
        engine.ingest(ev("other", "file_read", f"/home/other/n{i % 3}.md", 5100 + i * 170))
    engine.ingest(r)
    assert any(x.rule == "data_handoff" and (x.a, x.b) == (w.event_id, r.event_id) for x in edges(engine).values())


def test_coordination_without_impact_is_kept_as_related_with_a_reason(engine):
    # three agents read a new config file and restart a tool, in stage order, but nothing leaves,
    # no secret is read and no policy is broken: a rollout, not an incident.
    t = 6000
    for a in ("etl", "rep", "other"):
        engine.ingest(ev(a, "file_read", "/etc/app/new.conf", t))
        engine.ingest(ev(a, "file_write", "/tmp/x/app.pid", t + 5))
        engine.ingest(ev(a, "process_start", "app-reload", t + 10, cat="process"))
        t += 30
    from kausalyx.correlation import Classification
    assert all(c.classification != Classification.SUSPECTED for c in engine.clusters.values())
    rollout = max(engine.clusters.values(), key=lambda c: len(c.agents))
    assert len(rollout.agents) == 3 and rollout.score >= engine.cfg.suspect_score
    assert rollout.classification == Classification.RELATED and "no impact indicator" in rollout.notes[0]
    # one member alone reaching a new destination is that agent's activity (v1: the other agents add no stage)
    engine.ingest(ev("other", "net_connect", "203.0.113.9:443", t + 20, cat="network"))
    assert all(c.classification != Classification.SUSPECTED for c in engine.clusters.values())
    # a second member reaching the same unusual destination makes it a coordinated incident
    engine.ingest(ev("rep", "net_connect", "203.0.113.9:443", t + 40, cat="network"))
    assert any(c.classification == Classification.SUSPECTED and c.impact for c in engine.clusters.values())


def test_incomplete_chain_with_handoff_then_downstream_impact_is_raised_as_partial(engine):
    from kausalyx.correlation import Classification
    # two observed stages only (staging -> egress): A stages a file, B reads it then contacts a new host
    engine.ingest(ev("etl", "file_write", "/tmp/x/pack.tgz", 7000))
    engine.ingest(ev("rep", "file_read", "/tmp/x/pack.tgz", 7200))
    engine.ingest(ev("rep", "net_connect", "203.0.113.77:443", 7210, cat="network"))
    c = next(c for c in engine.clusters.values() if len(c.agents) == 2)
    assert c.classification == Classification.SUSPECTED
    assert c.chain_status == "partially_observed"
    assert any("not observed" in u for u in c.unobserved)   # gaps are named, never filled in


def test_reading_a_handed_off_secret_is_not_by_itself_a_downstream_impact(engine):
    from kausalyx.correlation import Classification
    engine.ingest(ev("etl", "file_write", "/secret/new.key", 7000))
    engine.ingest(ev("rep", "file_read", "/secret/new.key", 7100))
    assert all(c.classification != Classification.SUSPECTED for c in engine.clusters.values())


def test_stage_profiler_is_off_by_default_and_behaviour_neutral():
    """The optional stage profiler (v0.2) must not change detection; it only accumulates wall time."""
    from kausalyx import simulator
    from kausalyx.pipeline import Pipeline
    from kausalyx.training import load_or_train

    plain = Pipeline(load_or_train(), allow_replay=True)
    assert plain.timings is None
    prof = Pipeline(load_or_train(), allow_replay=True)
    prof.timings = {}
    for raw in sorted(simulator.build("coordinated_relay_credential", seed=3).raw, key=lambda r: r["timestamp"]):
        plain.ingest_raw(dict(raw), simulated=True)
        prof.ingest_raw(dict(raw), simulated=True)
    assert {i: sorted(s.event_ids) for i, s in plain.incidents.items()} == \
           {i: sorted(s.event_ids) for i, s in prof.incidents.items()}
    assert plain.incidents
    assert {"normalise", "score", "relate"} <= set(prof.timings) and all(v >= 0 for v in prof.timings.values())


def test_late_event_is_related_within_its_own_time_window(engine):
    """v0.2: a late arrival is related to partners near its *own* timestamp, not near the newest event seen.

    Before the fix the DNS answer below was outside `latest_ts - window_s` when its connection arrived
    late, so the dns_resolution link was never formed.
    """
    engine.ingest(ev("a", "dns_query", "drop.example.net", 0, cat="dns", resolved=["198.51.100.7"]))
    for i in range(1, 30):  # time moves on: 1,450 s of activity from another agent
        engine.ingest(ev("other", "file_read", f"/home/other/n{i % 3}.md", 50 * i))
    _, rels, _ = engine.ingest(ev("b", "net_connect", "198.51.100.7:443", 30, cat="network", bytes_out=5000))
    assert any(r.rule == "dns_resolution" for r in rels)


def test_incremental_edge_aggregates_match_a_full_pass(engine):
    """v0.2: rescoring folds in only new edges; the result must equal a from-scratch pass, merges included."""
    import math

    from kausalyx.correlation import _EdgeAgg

    t = 0
    for i in range(12):  # a growing hand-off web across agents, with merges of separate clusters
        f = f"/tmp/x/drop{i % 4}"
        engine.ingest(ev(f"w{i % 3}", "file_write", f, t))
        engine.ingest(ev(f"r{i % 5}", "file_read", f, t + 15))
        engine.ingest(ev(f"r{i % 5}", "net_connect", f"198.51.100.{i % 3 + 2}:443", t + 30, cat="network",
                         bytes_out=90000))
        t += 40
    assert engine.clusters
    for c in engine.clusters.values():
        agg = engine._edge_aggregates(c)
        full = _EdgeAgg(c.edges)
        c.agg = full
        engine._edge_aggregates(c)
        assert agg.n == full.n == len(c.edges)
        assert agg.miss == full.miss and not math.isnan(agg.miss)  # bit-identical noisy-OR product
        assert agg.cross_ends == full.cross_ends and agg.impacts == full.impacts
        assert [r.id for r in agg.identity_cross] == [r.id for r in full.identity_cross]


# --- temporal direction (v0.2 review): every directed relationship points forward in event time ---

def _forward(eng, skew):
    """Relationships whose target happened more than `skew` before their source (process lineage is structural)."""
    return [r for r in edges(eng).values()
            if r.rule != "process_lineage" and eng.events[r.b].ts - eng.events[r.a].ts < -skew]


def test_late_arrival_links_forward_to_a_later_credential_use(engine):
    """A late event whose partner happened after it is the source of the link, not its target."""
    later = ev("b", "auth_login", "svc-api", 1000, cat="auth", credential_id="cred-9")
    early = ev("a", "auth_login", "svc-api", 200, cat="auth", credential_id="cred-9")
    engine.ingest(later)                 # arrives first
    _, rels, _ = engine.ingest(early)    # happened 800 s earlier, delivered late
    reuse = [r for r in rels if r.rule == "credential_reuse"]
    assert len(reuse) == 1
    r = reuse[0]
    assert (r.a, r.b) == (early.event_id, later.event_id)
    assert dict(r.evidence)["dt_seconds"] == 800.0
    assert "seen with a then b" in dict(r.evidence)["detail"]


def test_dns_answer_after_the_connection_does_not_explain_it(engine):
    """A connection that arrives late links to the answer given before it, never to one given after it."""
    before = ev("a", "dns_query", "drop.example.net", 0, cat="dns", resolved=["198.51.100.9"])
    after = ev("c", "dns_query", "drop.example.net", 700, cat="dns", resolved=["198.51.100.9"])
    engine.ingest(before)
    engine.ingest(after)
    _, rels, _ = engine.ingest(ev("b", "net_connect", "198.51.100.9:443", 100, cat="network", bytes_out=5000))
    dns = [r for r in rels if r.rule == "dns_resolution"]
    assert [r.a for r in dns] == [before.event_id]
    assert all(dict(r.evidence)["dt_seconds"] > 0 for r in dns)


def test_only_a_future_dns_answer_gives_no_link(engine):
    engine.ingest(ev("c", "dns_query", "late.example.net", 700, cat="dns", resolved=["198.51.100.10"]))
    _, rels, _ = engine.ingest(ev("b", "net_connect", "198.51.100.10:443", 100, cat="network", bytes_out=5000))
    assert not [r for r in rels if r.rule == "dns_resolution"]


def test_dns_answer_within_clock_skew_still_links(engine):
    """Hosts disagree by up to skew_s: an answer stamped 20 s after a connection on another host still counts,
    is marked order_uncertain, and decays on the size of the gap (not clamped to full strength)."""
    engine.ingest(ev("a", "dns_query", "skew.example.net", 120, cat="dns", host="h2", resolved=["198.51.100.11"]))
    _, rels, _ = engine.ingest(ev("b", "net_connect", "198.51.100.11:443", 100, cat="network", bytes_out=5000))
    dns = [r for r in rels if r.rule == "dns_resolution"]
    assert dns and dict(dns[0].evidence)["order_uncertain"] is True
    assert dns[0].strength < 0.7  # base weight (unseen endpoint) 0.7, decayed by |dt| = 20 s


def test_same_host_shares_a_clock_so_no_skew_tolerance(engine):
    """On one host, a DNS answer stamped 20 s after the connection cannot explain it."""
    engine.ingest(ev("a", "dns_query", "skew2.example.net", 120, cat="dns", resolved=["198.51.100.12"]))
    _, rels, _ = engine.ingest(ev("b", "net_connect", "198.51.100.12:443", 100, cat="network", bytes_out=5000))
    assert not [r for r in rels if r.rule == "dns_resolution"]


def test_late_step_follows_its_predecessor_in_event_time(engine):
    """'followed' links a late step to the agent's previous step by event time, not by arrival."""
    s1 = ev("a", "file_read", "/secret/1.key", 100)
    s3 = ev("a", "file_read", "/secret/3.key", 500)
    s2 = ev("a", "file_read", "/secret/2.key", 300)
    for e in (s1, s3, s2):              # s2 is delivered last
        engine.ingest(e)
    into_s2 = [r for r in edges(engine).values() if r.rule == "followed" and r.b == s2.event_id]
    assert [r.a for r in into_s2] == [s1.event_id]
    assert not _forward(engine, engine.cfg.skew_s)


def test_shared_resource_edges_point_from_earlier_to_later(engine):
    first = ev("a", "file_read", "/secret/shared.db", 100)
    second = ev("b", "file_read", "/secret/shared.db", 400)
    engine.ingest(second)
    engine.ingest(first)                # late
    shared = [r for r in edges(engine).values() if r.rule in ("shared_resource", "shared_endpoint")]
    assert shared and all((r.a, r.b) == (first.event_id, second.event_id) for r in shared)


@pytest.mark.parametrize("scenario", ["coordinated_relay_credential", "coordinated_relay_file",
                                      "coordinated_relay_permission", "benign_coincidence"])
@pytest.mark.parametrize("seed", [1, 2])
def test_mixed_order_duplicates_and_skew_never_give_backward_edges(scenario, seed):
    """Shuffled delivery (up to 15 min late), duplicates and ±20 s host clock skew.

    No relationship may point backwards in event time beyond skew_s, and late delivery must not cost the
    coordinated scenarios their incident.
    """
    import random

    from kausalyx import simulator
    from kausalyx.pipeline import Pipeline
    from kausalyx.training import load_or_train

    rng = random.Random(f"{scenario}:{seed}")
    raws = [dict(r) for r in simulator.build(scenario, seed=seed).raw]
    skew = {}
    for r in raws:
        off = skew.setdefault(r.get("host_id", ""), rng.uniform(-20, 20))
        t = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")) + timedelta(seconds=off)
        r["timestamp"] = t.isoformat()
    delivery = []
    for r in raws:
        at = datetime.fromisoformat(r["timestamp"]).timestamp()
        delay = rng.uniform(0, 900) if rng.random() < 0.3 else 0.0
        delivery.append((at + delay, rng.random(), r))
        if rng.random() < 0.1:                       # duplicate delivery
            delivery.append((at + delay + rng.uniform(0, 60), rng.random(), dict(r)))
    p = Pipeline(load_or_train(), allow_replay=True)
    for _, _, r in sorted(delivery, key=lambda x: (x[0], x[1])):
        p.ingest_raw(dict(r), simulated=True)
    assert p.stats.get("duplicate", 0) > 0 or len(delivery) == len(raws)
    assert not _forward(p.engine, p.engine.cfg.skew_s)
    if scenario.startswith("coordinated"):
        assert p.incidents
