"""Cross-Agent Incident Graph.

Builds the graph for one cluster. Every node and edge is derived from stored
telemetry or from a correlation relationship; nothing is decorative. Each edge
carries `basis` (observed / inferred), a confidence and the event ids that
support it.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .anomaly import resource_key
from .correlation import CorrelationEngine
from .schema import Category


def _node(nodes: dict[str, dict], nid: str, kind: str, label: str, **attrs: Any) -> str:
    if nid not in nodes:
        nodes[nid] = {"id": nid, "kind": kind, "label": label, **attrs}
    return nid


def build_graph(engine: CorrelationEngine, event_ids: set[str]) -> dict[str, Any]:
    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}
    members = sorted((engine.events[i] for i in event_ids if i in engine.events), key=lambda s: s.event.ts)

    def edge(src: str, dst: str, rel: str, basis: str, confidence: float, evidence_events: list[str], **attrs: Any) -> None:
        eid = f"{rel}:{src}->{dst}"
        if eid in edges:
            edges[eid]["evidence_events"] = sorted(set(edges[eid]["evidence_events"]) | set(evidence_events))
            return
        attrs.setdefault("evidence_class", "observed" if basis == "observed" else "inferred")
        edges[eid] = {"id": eid, "source": src, "target": dst, "relation": rel, "basis": basis,
                      "confidence": round(confidence, 3), "evidence_events": evidence_events, **attrs}

    workloads_by_resource: dict[str, set[str]] = defaultdict(set)
    agents_by_resource: dict[str, set[str]] = defaultdict(set)
    prev_by_agent: dict[str, str] = {}

    for se in members:
        e = se.event
        eid = e.event_id
        a = _node(nodes, f"agent:{e.agent_id}", "agent", e.agent_id, role=e.metadata.get("role"))
        s = _node(nodes, f"sandbox:{e.sandbox_id}", "sandbox", e.sandbox_id)
        h = _node(nodes, f"host:{e.host_id}", "host", e.host_id)
        w = _node(nodes, f"workload:{e.workload_id}", "workload", e.workload_id)
        _node(nodes, f"event:{eid}", "event", e.event_type, event_id=eid, agent_id=e.agent_id, ts=e.timestamp.isoformat(),
              category=e.category.value, resource=e.resource, stage=se.stage, anomaly=round(se.anomaly, 3),
              severity=se.severity.label, notable=se.notable, integrity=e.integrity.value,
              findings=[f.kind for f in se.findings], simulated=e.simulated, late_by_s=round(se.late_by_s, 1))
        edge(a, s, "ran_in", "observed", 1.0, [eid])
        edge(s, h, "hosted_on", "observed", 1.0, [eid])
        edge(a, w, "member_of", "observed", 1.0, [eid])
        edge(a, f"event:{eid}", "performed", "observed", 1.0, [eid])
        if e.agent_id in prev_by_agent:
            # structural: the agent's previous event in this incident (distinct from the correlation rule "followed")
            edge(f"event:{prev_by_agent[e.agent_id]}", f"event:{eid}", "next_by_agent", "observed", 1.0,
                 [prev_by_agent[e.agent_id], eid])
        prev_by_agent[e.agent_id] = eid

        if e.resource and e.category != Category.COLLECTOR:
            rk = resource_key(e)
            if e.category in (Category.NETWORK, Category.DNS):
                r = _node(nodes, f"endpoint:{rk}", "endpoint", e.resource)
                edge(f"event:{eid}", r, "communicated_with", "observed", 1.0, [eid])
            elif e.category in (Category.PROCESS, Category.TOOL):
                r = _node(nodes, f"process:{e.host_id}:{e.resource}:{e.metadata.get('pid', '')}", "process", e.resource,
                          pid=e.metadata.get("pid"))
                edge(f"event:{eid}", r, "executed", "observed", 1.0, [eid])
            else:
                r = _node(nodes, f"resource:{rk}", "resource", e.resource)
                edge(f"event:{eid}", r, "accessed", "observed", 1.0, [eid], action=e.action)
            agents_by_resource[r].add(e.agent_id)
            workloads_by_resource[r].add(w)
            for f in se.findings:
                if f.kind in ("policy_violation", "sandbox_boundary"):
                    edge(f"event:{eid}", r, "violated_policy_for", "observed", 1.0, [eid], detail=f.detail)
        cred = e.metadata.get("credential_id")
        if cred:
            c = _node(nodes, f"credential:{cred}", "credential", str(cred))
            edge(f"event:{eid}", c, "used_credential", "observed", 1.0, [eid])
            agents_by_resource[c].add(e.agent_id)
            workloads_by_resource[c].add(w)

    for r, ws in workloads_by_resource.items():
        if len(agents_by_resource[r]) >= 2:
            nodes[r]["shared_by"] = sorted(agents_by_resource[r])
            for w in ws:
                ev = [n["event_id"] for n in nodes.values() if n["kind"] == "event"
                      and f"workload:{engine.events[n['event_id']].event.workload_id}" == w
                      and any(x["source"] == f"event:{n['event_id']}" and x["target"] == r for x in edges.values())]
                edge(w, r, "depended_on", "observed", 1.0, ev, detail="resource shared by several agents in this incident")

    rel_ids: list[str] = []
    seen = set()
    for se in members:
        for r in engine.edges_by_event.get(se.event.event_id, []):
            if r.id in seen or r.a not in event_ids or r.b not in event_ids:
                continue
            seen.add(r.id)
            rel_ids.append(r.id)
            ev = dict(r.evidence)
            d = r.to_dict()
            edge(f"event:{r.a}", f"event:{r.b}", r.rule, r.basis, r.strength, [r.a, r.b],
                 correlation=True, relationship_id=r.id, detail=ev.get("detail", ""), evidence=ev,
                 confidence_band=r.confidence, interpretation=d["interpretation"],
                 evidence_class=d["evidence_class"], order_uncertain=d["order_uncertain"], explanation=d["explanation"],
                 source_ts=engine.events[r.a].event.timestamp.isoformat(),
                 target_ts=engine.events[r.b].event.timestamp.isoformat(), dt_seconds=d["dt_seconds"])

    return {"nodes": list(nodes.values()), "edges": list(edges.values()), "relationship_ids": rel_ids}
