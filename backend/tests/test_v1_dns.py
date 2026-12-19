"""v1 DNS correlation regressions (docs/v1/CORRELATION_RULES.md, dns_resolution).

Covers: normal sequence, delayed DNS, delayed connection, duplicate answers, several agents resolving the same
name, shared infrastructure, a reused address, clock skew, missing DNS, and answers outside the window.
"""
from datetime import datetime, timedelta, timezone

import pytest

from kausalyx.anomaly import Baseline
from kausalyx.correlation import CorrelationEngine, EngineConfig, is_identity
from kausalyx.normalize import Normaliser

T0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
_n = 0
DROP, DROP_IP = "push-kalo.top", "203.0.113.50"
CDN_IP = "203.0.113.80"


def ev(agent, etype, resource, t, cat="file", host="h1", **meta):
    global _n
    _n += 1
    raw = {"event_id": f"d{_n}", "timestamp": (T0 + timedelta(seconds=t)).isoformat(), "agent_id": agent,
           "workload_id": f"w-{agent}", "sandbox_id": f"s-{agent}", "host_id": host, "category": cat,
           "event_type": etype, "resource": resource, "action": etype, "source": "test",
           "metadata": {"role": agent, **meta}}
    res = Normaliser(allow_replay=True).normalise(raw)
    assert res.status == "accepted", res.reason
    return res.event


def dns(agent, name, ip, t, host="h1"):
    return ev(agent, "dns_query", name, t, cat="dns", host=host, resolved=[ip])


def conn(agent, ip, t, host="h1", size=5_000_000):
    return ev(agent, "net_connect", f"{ip}:443", t, cat="network", host=host, bytes_out=size)


@pytest.fixture()
def engine():
    # Baseline: the CDN address answers for two names and is reached by three roles; the drop site is unseen.
    warm = [dns("x", "static.cdn-a.com", CDN_IP, -9000), conn("x", CDN_IP, -8990),
            dns("y", "img.cdn-b.net", CDN_IP, -8000), conn("y", CDN_IP, -7990), conn("z", CDN_IP, -7000),
            dns("x", "known.example.org", "198.51.100.7", -6000), conn("x", "198.51.100.7", -5990)]
    b = Baseline().fit(warm).calibrate(warm)
    return CorrelationEngine(b, EngineConfig())


def links(rels, rule="dns_resolution"):
    return [r for r in rels if r.rule == rule]


def test_normal_sequence_unseen_endpoint_passed_on(engine):
    engine.ingest(dns("a", DROP, DROP_IP, 0, host="h1"))
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 60, host="h2"))
    (r,) = links(rels)
    assert dict(r.evidence)["endpoint"] == "unseen_endpoint_passed_on" and is_identity(r)


def test_delayed_dns_answer_links_forward_when_it_arrives(engine):
    c = conn("b", DROP_IP, 60, host="h2")
    _, rels, _ = engine.ingest(c)
    assert not links(rels)
    d = dns("a", DROP, DROP_IP, 0, host="h1")
    _, rels, _ = engine.ingest(d)  # arrives after the connection it explains
    (r,) = links(rels)
    assert (r.a, r.b) == (d.event_id, c.event_id)
    assert dict(r.evidence)["delivery"] == "late_dns" and dict(r.evidence)["dt_seconds"] == 60


def test_delayed_connection_still_links(engine):
    engine.ingest(dns("a", DROP, DROP_IP, 0, host="h1"))
    engine.ingest(ev("q", "file_read", "/data/x", 500))
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 40, host="h2"))  # event time 40, delivered after t=500
    assert links(rels)


def test_dns_answer_after_the_connection_never_explains_it(engine):
    engine.ingest(conn("b", DROP_IP, 60, host="h2"))
    _, rels, _ = engine.ingest(dns("a", DROP, DROP_IP, 400, host="h1"))  # later by event time, beyond skew
    assert not links(rels)


def test_duplicate_answers_point_forward_and_are_not_backward(engine):
    engine.ingest(dns("a", DROP, DROP_IP, 0, host="h1"))
    engine.ingest(dns("a", DROP, DROP_IP, 2, host="h1"))  # resolver retry, same answer
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 60, host="h2"))
    assert len(links(rels)) == 2
    assert all(engine.events[r.b].ts >= engine.events[r.a].ts for r in rels)


def test_agent_that_resolved_the_name_itself_gets_only_a_weak_cross_agent_link(engine):
    engine.ingest(dns("a", DROP, DROP_IP, 0, host="h1"))
    engine.ingest(dns("b", DROP, DROP_IP, 50, host="h2"))
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 60, host="h2"))
    cross = [r for r in links(rels) if engine.events[r.a].event.agent_id == "a"]
    assert all(dict(r.evidence)["endpoint"] == "connecting_agent_resolved_it_too" and not is_identity(r)
               for r in cross)


def test_shared_infrastructure_is_weak_evidence(engine):
    engine.ingest(dns("a", "relay-new.site", CDN_IP, 0, host="h1"))  # new name on a shared address
    _, rels, _ = engine.ingest(conn("b", CDN_IP, 300, host="h2"))
    assert all(r.strength <= 0.15 for r in links(rels))
    assert not [r for r in links(rels) if is_identity(r)]


def test_reused_address_reached_by_many_roles_is_shared(engine):
    assert engine.baseline.endpoint_profile("anything.example", CDN_IP)["shared_infrastructure"]
    assert not engine.baseline.endpoint_profile(DROP, DROP_IP)["shared_infrastructure"]


def test_clock_skew_between_hosts_marks_order_uncertain(engine):
    engine.ingest(dns("a", DROP, DROP_IP, 20, host="h1"))
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 0, host="h2"))
    (r,) = links(rels)
    assert dict(r.evidence)["order_uncertain"] is True


def test_missing_dns_gives_no_dns_link(engine):
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 60, host="h2"))
    assert not links(rels)


def test_seen_endpoint_outside_the_window_is_not_linked(engine):
    engine.ingest(dns("a", "known.example.org", "198.51.100.7", 0, host="h1"))
    _, rels, _ = engine.ingest(conn("b", "198.51.100.7", 1200, host="h2"))  # beyond window_s = 900
    assert not links(rels)


def test_unseen_endpoint_keeps_the_identity_horizon(engine):
    engine.ingest(dns("a", DROP, DROP_IP, 0, host="h1"))
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 1800, host="h2"))  # 30 min: identity horizon, not tau_s
    assert links(rels)
    _, rels, _ = engine.ingest(conn("c", DROP_IP, 16000, host="h3"))  # beyond the 4 h identity window
    assert not [r for r in links(rels) if engine.events[r.a].event.agent_id == "a"]


def test_name_resolved_across_the_fleet_is_not_a_hand_off(engine):
    # Status-page style lookup: several agents resolve the same new name; one agent's own answer arrives late.
    engine.ingest(dns("a", DROP, DROP_IP, 0, host="h1"))
    engine.ingest(dns("c", DROP, DROP_IP, 5, host="h3"))
    engine.ingest(dns("d", DROP, DROP_IP, 8, host="h4"))
    _, rels, _ = engine.ingest(conn("b", DROP_IP, 30, host="h2"))
    assert links(rels) and not [r for r in links(rels) if is_identity(r)]
