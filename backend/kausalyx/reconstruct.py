"""Incident reconstruction.

Turns a correlated cluster into an investigation. Every statement is tagged
with its epistemic kind and the telemetry that backs it:

* observed   - directly present in a telemetry record
* inferred   - a relationship the engine derived between records
* hypothesis - an interpretation of the whole chain (never stated as fact)
* unknown    - something the available telemetry cannot answer

v1 adds a structured explanation in ten sections (summary, suspected behaviour, agents, event sequence, key
relationships, supporting evidence, alternative benign explanations, missing evidence, confidence, recommended
steps). Each item carries one of the labels observed / correlated / inferred / suspected / unverified, and a
telemetry completeness assessment that is explained, never a probability.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .correlation import Classification, CorrelationEngine, ScoredEvent
from .policy import STAGES
from .schema import Category, Integrity, Severity

RULE_TEXT = {
    "data_handoff": "wrote an object that a different agent later read",
    "permission_enables": "changed permissions on an object a different agent then used",
    "credential_reuse": "used the same credential as a different agent",
    "dns_resolution": "resolved a name whose address was then contacted",
    "process_lineage": "spawned a process observed in a different sandbox",
    "shared_resource": "shared a rarely-shared resource",
    "shared_endpoint": "contacted the same endpoint",
    "followed": "took the next notable step",
    "sequence_similarity": "repeated a similar action sequence",
    "colocated_novel_activity": "worked in the same unusual location as",
}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _why_notable(se: ScoredEvent, threshold: float) -> list[str]:
    why = []
    if se.findings:
        why += [f"{f.kind}: {f.detail}" for f in se.findings]
    if se.anomaly >= threshold:
        why.append(f"behavioural anomaly percentile {se.anomaly:.3f} for role {se.event.metadata.get('role', '?')}")
    if se.novel:
        why.append("resource family never used by this agent role in the baseline")
    return why


BENIGN_ALTERNATIVES = {
    "data_handoff": "a scheduled export, backup or shared dataset that one agent publishes and others consume",
    "permission_enables": "a deployment step that widens permissions so a service can use a file",
    "credential_reuse": "a shared service identity used by several agents by design",
    "dns_resolution": "a common external service (package mirror, status page, CDN) looked up by several agents",
    "shared_resource": "common configuration or a shared directory that several agents read",
    "shared_endpoint": "a shared internal service or the usual off-site destination",
    "colocated_novel_activity": "a new project directory that several agents started using at the same time",
    "sequence_similarity": "agents running the same job template",
    "process_lineage": "an orchestrator that legitimately starts workers in other sandboxes",
}


def completeness(engine: CorrelationEngine, members: list[ScoredEvent], cluster: Any,
                 collectors: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """How much of the telemetry around this incident was seen, with reasons. A rating, not a probability."""
    lo, hi = members[0].event.ts - 120, members[-1].event.ts + 120
    hosts = sorted({m.event.host_id for m in members})
    sources = sorted({m.event.source for m in members})
    gaps = [se.event for se in engine.events.values()
            if se.event.category == Category.COLLECTOR and se.event.event_type in ("telemetry_gap", "collector_silent")
            and lo <= se.ts <= hi and se.event.host_id in hosts]
    skew = engine.cfg.skew_s
    late = [m for m in members if m.late_by_s > skew]
    invalid = [m.event.event_id for m in members if m.event.integrity == Integrity.INVALID]
    unsigned = [m.event.event_id for m in members if m.event.integrity == Integrity.UNSIGNED]
    missing_stages = [u for u in getattr(cluster, "unobserved", []) if u.startswith("stage ")]
    limits: list[dict[str, Any]] = []
    for c in collectors or []:
        if c.get("host_id") in hosts:
            for cap, text in sorted((c.get("capabilities") or {}).items()):
                if str(text).startswith(("not observed", "partially")):
                    limits.append({"collector": c.get("instance"), "host_id": c.get("host_id"), "capability": cap,
                                   "statement": text})
    reasons: list[str] = []
    if gaps:
        reasons.append(f"{len(gaps)} telemetry gap or silence report(s) on the incident's hosts in its time window")
    if invalid:
        reasons.append(f"{len(invalid)} event(s) failed signature verification")
    if late:
        reasons.append(f"{len(late)} event(s) arrived more than {skew:.0f} s after later events had been seen")
    if missing_stages:
        reasons.append(f"{len(missing_stages)} stage(s) between observed ones were not seen")
    if unsigned:
        reasons.append(f"{len(unsigned)} event(s) come from a source that does not sign telemetry")
    if limits:
        reasons.append(f"{len(limits)} declared collector limitation(s) on these hosts (e.g. "
                       f"{limits[0]['capability']}: {limits[0]['statement']})")
    rating = "degraded" if (gaps or invalid) else "partial" if reasons else "complete"
    return {"rating": rating, "reasons": reasons or ["no gaps, late arrivals, missing stages or unsigned events found"],
            "hosts": hosts, "sources": sources, "telemetry_gaps": [g.event_id for g in gaps],
            "late_events": [{"event_id": m.event.event_id, "late_by_s": round(m.late_by_s, 1)} for m in late],
            "integrity_failed": invalid, "unsigned": unsigned, "missing_stages": missing_stages,
            "collector_limitations": limits,
            "note": "A rating of what was seen, not a probability that the reconstruction is right."}


def reconstruct(engine: CorrelationEngine, event_ids: set[str], incident_id: str | None = None,
                collectors: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    members = sorted((engine.events[i] for i in event_ids if i in engine.events), key=lambda s: s.event.ts)
    if not members:
        raise ValueError("empty cluster")
    cluster = engine.cluster_of(members[0].event.event_id)
    rels = []
    seen = set()
    for m in members:
        for r in engine.edges_by_event.get(m.event.event_id, []):
            if r.id not in seen and r.a in event_ids and r.b in event_ids:
                seen.add(r.id)
                rels.append(r)
    rels.sort(key=lambda r: engine.events[r.b].event.ts)
    incoming: dict[str, list] = {}
    for r in rels:
        incoming.setdefault(r.b, []).append(r)

    thr = engine.notable_thr
    agents: dict[str, dict[str, Any]] = {}
    for m in members:
        e = m.event
        a = agents.setdefault(e.agent_id, {"agent_id": e.agent_id, "role": e.metadata.get("role"),
                                           "sandbox_id": e.sandbox_id, "host_id": e.host_id,
                                           "workload_id": e.workload_id, "events": 0,
                                           "first_ts": e.timestamp.isoformat(), "stages": []})
        a["events"] += 1
        a["last_ts"] = e.timestamp.isoformat()
        if m.stage and m.stage not in a["stages"]:
            a["stages"].append(m.stage)

    first = next((m for m in members if m.notable), members[0])
    timeline = [{
        "event_id": m.event.event_id, "ts": m.event.timestamp.isoformat(), "agent_id": m.event.agent_id,
        "sandbox_id": m.event.sandbox_id, "host_id": m.event.host_id, "category": m.event.category.value,
        "event_type": m.event.event_type, "resource": m.event.resource, "action": m.event.action,
        "expected_policy": m.event.expected_policy, "observed": m.event.observed, "source": m.event.source,
        "integrity": m.event.integrity.value, "simulated": m.event.simulated, **m.summary(),
        "why_notable": _why_notable(m, thr),
        "late": m.late_by_s > engine.cfg.skew_s,
        "links_in": [{"from": r.a, "rule": r.rule, "basis": r.basis, "evidence_class": r.evidence_class,
                      "strength": round(r.strength, 3), "relationship_id": r.id} for r in incoming.get(m.event.event_id, [])],
    } for m in members]

    statements: list[dict[str, Any]] = []

    def say(kind: str, text: str, events: list[str], relationships: list[str] | None = None,
            evidence_class: str | None = None) -> None:
        st: dict[str, Any] = {"id": f"S{len(statements) + 1}", "kind": kind, "text": text,
                              "evidence_events": events, "relationships": relationships or []}
        if evidence_class:
            st["evidence_class"] = evidence_class
        statements.append(st)

    # Observed facts: one per notable event, straight from the record.
    for m in members:
        if m.notable or m.findings:
            e = m.event
            say("observed", f"{e.timestamp.strftime('%H:%M:%S')} {e.agent_id} ({e.sandbox_id}) {e.event_type} "
                            f"{e.resource or ''} [source {e.source}, integrity {e.integrity.value}]".strip(),
                [e.event_id])
    # Links between agents, labelled by evidence class (observed / correlated / inferred).
    for r in rels:
        a, b = engine.events[r.a].event, engine.events[r.b].event
        if a.agent_id == b.agent_id:
            continue
        say("link", f"{a.agent_id} {RULE_TEXT.get(r.rule, r.rule)} -> {b.agent_id} "
                    f"(rule {r.rule}, {r.evidence_class} link, strength {r.strength:.2f})", [r.a, r.b], [r.id],
            r.evidence_class)

    boundaries: list[dict[str, Any]] = []
    for m in members:
        for f in m.findings:
            if f.kind in ("policy_violation", "sandbox_boundary"):
                boundaries.append({"kind": f.kind, "detail": f.detail, "event_id": m.event.event_id, "basis": "observed"})
    for r in rels:
        a, b = engine.events[r.a].event, engine.events[r.b].event
        if a.sandbox_id != b.sandbox_id and r.rule in ("data_handoff", "permission_enables", "credential_reuse",
                                                        "process_lineage"):
            boundaries.append({"kind": "cross_sandbox_flow",
                               "detail": f"{r.rule} from {a.sandbox_id} to {b.sandbox_id} via {dict(r.evidence).get('resource') or dict(r.evidence).get('credential_id') or dict(r.evidence).get('ppid')}",
                               "event_id": r.b, "basis": "inferred", "relationship_id": r.id})
    egress = [m for m in members if m.stage == "egress" and m.event.category == Category.NETWORK]

    resources = sorted({m.event.resource for m in members if m.event.resource and m.event.category != Category.COLLECTOR})
    classification = cluster.classification if cluster else Classification.RELATED
    stages_seen = [s for s in STAGES if any(m.stage == s for m in members)]

    if classification in (Classification.SUSPECTED, Classification.CONFIRMED):
        path = " -> ".join(dict.fromkeys(m.event.agent_id for m in members))
        say("hypothesis", f"The activity across {path} may be one coordinated sequence progressing through "
                          f"{', '.join(stages_seen)}. This is an interpretation of correlated evidence, not proof of intent.",
            [m.event.event_id for m in members if m.notable], [r.id for r in rels])
        if egress:
            sent = sum(int(m.event.metadata.get("bytes_out", 0) or 0) for m in egress)
            say("hypothesis", f"Data staged earlier in the chain may have left via {', '.join(m.event.resource for m in egress)} "
                              f"({sent:,} bytes observed outbound). Payload contents are not in telemetry.",
                [m.event.event_id for m in egress])

    # Uncertainties derived from telemetry health and link types.
    uncertainties: list[dict[str, Any]] = []
    lo, hi = members[0].event.ts - 120, members[-1].event.ts + 120
    hosts = {m.event.host_id for m in members}
    for se in engine.events.values():
        e = se.event
        if e.category == Category.COLLECTOR and lo <= e.ts <= hi and e.host_id in hosts:
            uncertainties.append({"kind": e.event_type, "text": e.observed, "event_id": e.event_id})
            say("unknown", f"Telemetry from {e.resource} is incomplete around {e.timestamp.strftime('%H:%M:%S')}: "
                           f"{e.observed}. Events in that gap cannot be reconstructed.", [e.event_id])
    invalid = [m.event.event_id for m in members if m.event.integrity == Integrity.INVALID]
    if invalid:
        uncertainties.append({"kind": "integrity", "text": f"{len(invalid)} record(s) failed signature verification "
                                                           "and may have been altered", "event_ids": invalid})
    unsigned = [m.event.event_id for m in members if m.event.integrity == Integrity.UNSIGNED]
    if unsigned:
        uncertainties.append({"kind": "unsigned", "text": f"{len(unsigned)} record(s) come from a source that does not "
                                                          "sign telemetry; their origin is not cryptographically verified"})
    inferred_only = [r.id for r in rels if r.basis == "inferred"]
    if inferred_only:
        uncertainties.append({"kind": "inferred_links", "text": f"{len(inferred_only)} link(s) rest on statistical "
                                                                "similarity only", "relationships": inferred_only})
    say("unknown", "Agent intent, prompts and model reasoning are not part of runtime telemetry and are not used.", [])
    if egress:
        say("unknown", "The content of outbound transfers is not observed; only endpoints and byte counts.",
            [m.event.event_id for m in egress])

    next_steps: list[str] = []
    for r in rels:
        ev = dict(r.evidence)
        if r.rule == "data_handoff":
            next_steps.append(f"Preserve and inspect {ev.get('resource')} on the shared volume (hash, size, writer).")
        elif r.rule == "credential_reuse":
            next_steps.append(f"Rotate credential {ev.get('credential_id')} and review every use of it in the window.")
        elif r.rule == "permission_enables":
            next_steps.append(f"Check why permissions on {ev.get('resource')} were widened, and restore them.")
        elif r.rule == "process_lineage":
            next_steps.append(f"Trace how pid {ev.get('ppid')} could spawn into another sandbox.")
    for m in egress:
        next_steps.append(f"Query egress proxy / firewall logs for {m.event.resource} to confirm volume and destination owner.")
    if uncertainties:
        next_steps.append("Recover the missing or unverified telemetry from the collector hosts before closing.")
    next_steps.append("Request isolation of the involved workloads if the chain is still active.")
    next_steps = list(dict.fromkeys(next_steps))

    max_single = max(m.severity for m in members)
    crossed = cluster.crossed_at_event_ts if cluster else None
    severity = engine.severity_of(cluster) if cluster else Severity.LOW
    summary = (f"{len(agents)} agent(s), {len(members)} correlated event(s), {len(rels)} relationship(s). "
               f"Highest single-event severity: {max_single.label}. Combined assessment: "
               f"{classification.replace('_', ' ')} (score {cluster.score if cluster else 0:.2f}, severity {severity.label}).")

    comp = completeness(engine, members, cluster, collectors)
    chain_status = getattr(cluster, "chain_status", "unverified_hypothesis")
    explanation = _explain(engine, members, rels, cluster, classification, summary, statements, agents,
                           boundaries, comp, chain_status, next_steps, thr)

    return {
        "incident_id": incident_id,
        "classification": classification,
        "severity": severity.label,
        "score": cluster.score if cluster else 0.0,
        "score_breakdown": cluster.breakdown if cluster else {},
        "summary": summary,
        "what_happened": [s for s in statements if s["kind"] in ("hypothesis", "link")][:6],
        "agents": list(agents.values()),
        "first_suspicious_event": {"event_id": first.event.event_id, "ts": first.event.timestamp.isoformat(),
                                   "agent_id": first.event.agent_id, "reasons": _why_notable(first, thr)},
        "timeline": timeline,
        "relationships": [r.to_dict() for r in rels],
        "boundaries_violated": boundaries,
        "resources_affected": resources,
        "statements": statements,
        "uncertainties": uncertainties,
        # How much of the chain was seen. Stages between observed ones are named as gaps, never filled in.
        "chain_status": getattr(cluster, "chain_status", "unverified_hypothesis"),
        "unobserved": list(getattr(cluster, "unobserved", [])),
        "impact_indicators": list(getattr(cluster, "impact", [])),
        "engine_notes": list(getattr(cluster, "notes", [])),
        "next_steps": next_steps,
        "stages": stages_seen,
        "baseline_comparison": {
            "max_single_event_severity": max_single.label,
            "single_event_alerts": sum(1 for m in members if m.severity >= Severity.HIGH),
            "events_below_alert_threshold": sum(1 for m in members if m.severity < Severity.HIGH),
        },
        "detection": {
            "first_event_ts": _iso(members[0].event.ts),
            "provisional_at_event_ts": _iso(crossed) if crossed else None,
            "event_time_to_detection_s": round(crossed - members[0].event.ts, 1) if crossed else None,
        },
        "simulated": all(m.event.simulated for m in members),
        "completeness": comp,
        "explanation": explanation,
    }


def _explain(engine: CorrelationEngine, members: list[ScoredEvent], rels: list, cluster: Any, classification: str,
             summary: str, statements: list[dict[str, Any]], agents: dict[str, dict[str, Any]],
             boundaries: list[dict[str, Any]], comp: dict[str, Any], chain_status: str, next_steps: list[str],
             thr: float) -> dict[str, Any]:
    """The ten-section explanation (docs/v1/INCIDENT_RECONSTRUCTION.md). Every item names its evidence."""
    suspected = classification in (Classification.SUSPECTED, Classification.CONFIRMED)
    cross = [r for r in rels if engine.events[r.a].event.agent_id != engine.events[r.b].event.agent_id]
    by_class = {k: sum(1 for r in cross if r.evidence_class == k) for k in ("observed", "correlated", "inferred")}
    behaviour = [{"label": "suspected" if suspected else "unverified", "text": s["text"],
                  "evidence_events": s["evidence_events"]} for s in statements if s["kind"] == "hypothesis"]
    if not behaviour:
        behaviour = [{"label": "unverified", "text": "No coordinated behaviour is suspected: the events are related "
                      "activity that did not meet the incident criteria.", "evidence_events": []}]
    sequence = [{"label": "observed", "event_id": m.event.event_id, "ts": m.event.timestamp.isoformat(),
                 "agent_id": m.event.agent_id, "event_type": m.event.event_type, "resource": m.event.resource,
                 "stage": m.stage, "late_by_s": round(m.late_by_s, 1)}
                for m in members if m.notable or m.findings][:100]
    key = sorted(cross, key=lambda r: (-{"observed": 2, "correlated": 1, "inferred": 0}[r.evidence_class],
                                       -r.strength))[:12]
    key_rels = [{"label": r.evidence_class, "relationship_id": r.id, "rule": r.rule, "from_event": r.a,
                 "to_event": r.b, "from_agent": engine.events[r.a].event.agent_id,
                 "to_agent": engine.events[r.b].event.agent_id, "strength": round(r.strength, 3),
                 "order_uncertain": bool(dict(r.evidence).get("order_uncertain")),
                 "explanation": r.to_dict()["explanation"]} for r in key]
    support = [{"label": "observed", "text": s["text"], "evidence_events": s["evidence_events"]}
               for s in statements if s["kind"] == "observed"][:30]
    support += [{"label": "observed", "text": f"impact indicator: {i.split(': ', 1)[-1]}",
                 "evidence_events": [i.split(":", 1)[0]]} for i in getattr(cluster, "impact", [])]
    support += [{"label": "observed" if b["basis"] == "observed" else "correlated", "text": b["detail"],
                 "evidence_events": [b["event_id"]]} for b in boundaries]
    alts = []
    for rule in dict.fromkeys(r.rule for r in cross):
        if rule in BENIGN_ALTERNATIVES:
            alts.append({"label": "unverified", "text": f"{rule}: {BENIGN_ALTERNATIVES[rule]}",
                         "relationships": [r.id for r in cross if r.rule == rule][:5]})
    if any(dict(r.evidence).get("shared_in_baseline") for r in cross if r.rule == "credential_reuse"):
        alts.append({"label": "observed", "text": "the credential was already shared between roles in the baseline",
                     "relationships": [r.id for r in cross if dict(r.evidence).get("shared_in_baseline")][:5]})
    for n in getattr(cluster, "notes", []):
        alts.append({"label": "unverified", "text": n, "relationships": []})
    missing = [{"label": "unverified", "text": u} for u in getattr(cluster, "unobserved", [])]
    missing += [{"label": "unverified", "text": r} for r in comp["reasons"] if comp["rating"] != "complete"]
    missing.append({"label": "unverified", "text": "Agent intent, prompts and model reasoning are not part of runtime "
                                                   "telemetry; payload contents of transfers are not observed."})
    if chain_status == "confirmed_observed" and comp["rating"] == "complete":
        level = "high"
    elif chain_status in ("confirmed_observed", "partially_observed") and comp["rating"] != "degraded":
        level = "medium"
    else:
        level = "low"
    bd = getattr(cluster, "breakdown", {}) or {}
    confidence = {
        "level": level, "chain_status": chain_status, "completeness": comp["rating"],
        "cross_agent_links_by_class": by_class, "score": getattr(cluster, "score", 0.0), "score_breakdown": bd,
        "text": (f"{level.capitalize()} confidence that these events are related as shown (not that an attack "
                 f"occurred): {by_class['observed']} observed, {by_class['correlated']} correlated and "
                 f"{by_class['inferred']} inferred cross-agent link(s); chain {chain_status.replace('_', ' ')}; "
                 f"telemetry {comp['rating']}; {bd.get('stages_in_order', 0)} ordered stage(s), "
                 f"{len(getattr(cluster, 'impact', []))} impact indicator(s). The score is a weighted evidence "
                 "measure, not a probability."),
    }
    return {
        "incident_summary": {"label": "suspected" if suspected else "unverified", "text": summary},
        "suspected_behaviour": behaviour,
        "agents_involved": [{"label": "observed", **a} for a in agents.values()],
        "event_sequence": sequence,
        "key_relationships": key_rels,
        "supporting_evidence": support,
        "alternative_benign_explanations": alts or [{"label": "unverified", "text": "none derived from the evidence",
                                                     "relationships": []}],
        "missing_evidence": missing,
        "confidence": confidence,
        "recommended_investigation_steps": [{"label": "unverified", "text": t} for t in next_steps],
    }
