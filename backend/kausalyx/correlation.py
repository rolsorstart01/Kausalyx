"""Cross-agent correlation engine - the core of Kausalyx.

The engine never scores events in isolation. For each incoming event it looks,
through indices, for *relationships* with earlier events in a sliding window
(same object written then read, permission change then use, the same
credential, DNS answer then connection, process lineage, rare shared resource,
similar action sequences). Each relationship carries a strength, a basis
(`observed` when an identical identifier links the two events in telemetry,
`inferred` when the link is temporal/statistical) and the evidence fields.

Related events are merged into clusters with union-find. A cluster is then
scored from combined evidence, stage progression, agent breadth and anomaly
mass, and classified on the Latent Incident Discovery ladder.

Correlation is evidence of relationship, not proof of intent; the class names
say "suspected" for that reason, and only a human can confirm an incident.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from functools import cached_property
from itertools import islice
from typing import Any, Iterable

from .anomaly import Baseline, StreamScorer, resource_family, resource_key, role_of, token
from .policy import (STAGES, Finding, SandboxPolicy, deterministic_findings, is_external,
                     is_sensitive_path, single_event_severity, stage_of)
from .schema import Category, Event, Severity

WRITE_TYPES = {"file_write", "file_create", "file_rename"}
READ_TYPES = {"file_read", "file_open", "file_copy", "file_stat"}


@dataclass
class EngineConfig:
    window_s: float = 900.0          # how far back relationships are searched
    tau_s: float = 600.0             # temporal decay constant
    handoff_tau_s: float = 1800.0    # staged files can sit longer
    notable_anomaly: float = 0.995   # anomaly percentile that makes an event notable
    min_edge: float = 0.20           # weakest relationship kept
    skew_s: float = 30.0             # clock skew tolerated when ordering two events from different hosts
    same_host_skew_s: float = 1.0    # events on one host share a clock: only timestamp granularity is tolerated
    suspect_score: float = 0.60      # cluster score for a provisional incident
    related_score: float = 0.35
    min_progression: int = 3         # distinct ordered stages for "coordinated"
    # Links that rest on an identical identifier (same file written then read, same permission
    # target, same credential, parent/child process) are kept and decay over a longer horizon than
    # statistical links: the identity does not weaken with time, only coincidence becomes likelier,
    # which the rarity factor already handles. Inferred and co-access rules keep window_s/tau_s.
    identity_window_s: float = 14400.0
    identity_tau_s: float = 3600.0
    # How late (behind the newest event time seen) an event may arrive and still be related through the
    # time-window rules above. Windows are measured from the late event's own timestamp (v0.2 fix).
    late_tolerance_s: float = 1800.0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EngineConfig":
        known = {k: float(v) if k != "min_progression" else int(v) for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)


class Classification:
    ISOLATED = "isolated_anomaly"
    RELATED = "related_activity"
    SUSPECTED = "suspected_coordinated_incident"
    VIOLATION = "confirmed_policy_violation"
    CONFIRMED = "confirmed_security_incident"  # set only by a human analyst

    ORDER = [ISOLATED, RELATED, VIOLATION, SUSPECTED, CONFIRMED]


@dataclass
class ScoredEvent:
    event: Event
    anomaly: float
    severity: Severity
    findings: list[Finding]
    stage: str | None
    rarity: float
    novel: bool
    notable: bool
    seq_tokens: tuple[str, ...] = ()
    ts: float = 0.0  # event.ts, cached: Event.ts converts the datetime on every access
    # v1: how far behind the newest event time already seen this event arrived (0 when in order), and its
    # position in arrival order. Both are reproduced on restart because events are replayed in arrival order.
    late_by_s: float = 0.0
    arrival: int = 0

    def summary(self) -> dict[str, Any]:
        return {
            "anomaly": round(self.anomaly, 4),
            "severity": self.severity.label,
            "stage": self.stage,
            "rarity": round(self.rarity, 3),
            "novel_for_role": self.novel,
            "notable": self.notable,
            "findings": [f.__dict__ | {"severity": f.severity.label} for f in self.findings],
            "late_by_s": round(self.late_by_s, 3),
            "arrival": self.arrival,
        }


# Strength is a rule weight decayed by the time gap, not a calibrated probability.
CONFIDENCE_MEANING = {
    "strong": "Strong (>= 0.7): the same object, credential or process was observed on both sides within a short gap. ",
    "moderate": "Moderate (0.4-0.7): a direct shared object, but common for these roles or separated by a long gap. ",
    "weak": "Weak (< 0.4): circumstantial; on its own this link would not justify an incident. ",
}
# v1 evidence classes shown to analysts (docs/v1/INCIDENT_RECONSTRUCTION.md):
#   observed   - both events carry the same rare value (file written then read, credential, process lineage,
#                an endpoint passed on); the link itself is a fact in the telemetry
#   correlated - both events carry a shared but common value, or one agent's consecutive steps: the shared value is
#                observed, its significance is not
#   inferred   - statistical similarity, no shared value
EVIDENCE_CLASS_MEANING = {
    "observed": "Observed link: both events carry the same rare value.",
    "correlated": "Correlated: a shared value is observed, but it is common enough that the link may be coincidence.",
    "inferred": "Inferred: statistical similarity only; a lead to check, not a fact.",
}
BASIS_MEANING = {
    "observed": "Observed: both cited events contain the shared value.",
    "inferred": "Inferred: a statistical similarity, not a shared value; treat as a lead to check.",
}


RULE_MEANING = {
    "data_handoff": "one agent wrote an object that a different agent later read",
    "permission_enables": "one agent changed permissions on an object a different agent then used",
    "credential_reuse": "two agents used the same credential",
    "dns_resolution": "a name was resolved and its address then contacted",
    "process_lineage": "a process spawned a process observed in a different sandbox",
    "shared_resource": "two agents used the same rarely-shared resource",
    "shared_endpoint": "two agents contacted the same endpoint",
    "followed": "the same agent's next notable step",
    "sequence_similarity": "two agents repeated a similar sequence of actions",
    "colocated_novel_activity": "two agents worked in the same unusual location",
}


@dataclass(frozen=True)
class Relationship:
    a: str  # earlier event id
    b: str  # later event id
    rule: str
    strength: float
    basis: str  # observed | inferred
    evidence: tuple[tuple[str, Any], ...]

    @cached_property
    def id(self) -> str:  # cached: read for every edge on every rescore of a cluster
        return f"{self.rule}:{self.a}->{self.b}"

    @property
    def confidence(self) -> str:
        return "strong" if self.strength >= 0.7 else "moderate" if self.strength >= 0.4 else "weak"

    @property
    def evidence_class(self) -> str:
        if self.basis != "observed":
            return "inferred"
        return "observed" if is_identity(self) else "correlated"

    def to_dict(self) -> dict[str, Any]:
        ev = dict(self.evidence)
        return {"id": self.id, "a": self.a, "b": self.b, "rule": self.rule,
                "strength": round(self.strength, 4), "basis": self.basis, "evidence": ev,
                "evidence_refs": [self.a, self.b], "confidence": self.confidence,
                "evidence_class": self.evidence_class, "order_uncertain": bool(ev.get("order_uncertain")),
                "dt_seconds": ev.get("dt_seconds"), "explanation": ev.get("detail") or RULE_MEANING.get(self.rule, self.rule),
                "interpretation": CONFIDENCE_MEANING[self.confidence] + EVIDENCE_CLASS_MEANING[self.evidence_class]}


@dataclass
class Cluster:
    id: str
    events: set[str] = field(default_factory=set)
    edges: dict[str, Relationship] = field(default_factory=dict)
    score: float = 0.0
    breakdown: dict[str, float] = field(default_factory=dict)
    classification: str = Classification.ISOLATED
    stages: list[str] = field(default_factory=list)
    agents: list[str] = field(default_factory=list)
    first_ts: float = 0.0
    crossed_at_event_ts: float | None = None  # event-time when it became a provisional incident
    impact: list[str] = field(default_factory=list)  # impact indicators among the evidential events
    notes: list[str] = field(default_factory=list)   # context for an analyst (why it was or was not raised)
    # How much of the chain was seen: confirmed_observed | partially_observed | inferred | unverified_hypothesis
    chain_status: str = "unverified_hypothesis"
    unobserved: list[str] = field(default_factory=list)  # stages / telemetry the chain lacks; never filled in
    # Running aggregates over `edges` (see CorrelationEngine._edge_aggregates); internal, never serialised.
    agg: "_EdgeAgg | None" = field(default=None, repr=False, compare=False)


@dataclass
class _EdgeAgg:
    """Aggregates over a cluster's edges in insertion order, extended as edges are appended.

    Rescoring used to walk every edge of a cluster on every new event, which made a large cluster cost
    O(edges) per event. Edges are only ever appended to a cluster's dict (new relationships, or another
    cluster's edges on a merge), so the aggregates can be extended with the new edges alone. The noisy-OR
    product is multiplied in the same order as before, so every score is bit-for-bit what a full pass
    gives. Anything else (a replaced edge, a different dict) forces a full recomputation.

    v1: statistical co-access links between the same two agents (shared_resource, shared_endpoint,
    colocated_novel_activity, sequence_similarity, non-identity dns_resolution) are one piece of evidence, not
    one per path: two agents that sweep the same directories produce dozens of weak links that say the same
    thing. Such edges are grouped per (rule, agent pair) and the group contributes its strongest edge only.
    The same holds for one agent's own consecutive steps (followed, sequence_similarity, its own DNS answers):
    a long routine sequence is one fact about that agent, grouped per (rule, agent). Identity links still
    contribute one factor each.
    """
    edges: dict[str, "Relationship"]
    n: int = 0
    miss: float = 1.0
    cross: int = 0
    cross_ends: set[str] = field(default_factory=set)
    identity_cross: list["Relationship"] = field(default_factory=list)  # observed identity links between agents
    impacts: list[str] = field(default_factory=list)
    groups: dict[tuple[str, str, str], float] = field(default_factory=dict)  # (rule, agent, agent) -> strongest
    shared_egress: bool = False  # two agents reached the same destination, unusual for both (v1)
    dirty: bool = False


GROUPED_RULES = frozenset({"shared_resource", "shared_endpoint", "colocated_novel_activity", "sequence_similarity",
                           "dns_resolution"})
GROUPED_SAME_AGENT = frozenset({"followed", "sequence_similarity", "dns_resolution"})
IDENTITY_RULES = frozenset({"data_handoff", "permission_enables", "credential_reuse", "process_lineage"})


def is_identity(r: "Relationship") -> bool:
    """An observed link resting on an identical, rare value: the identity rules, plus a DNS answer for an endpoint
    the baseline never saw that another agent then used without resolving it itself (v1)."""
    return r.rule in IDENTITY_RULES or (r.rule == "dns_resolution" and bool(dict(r.evidence).get("rare_endpoint")))


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, x: str) -> None:
        self.parent.setdefault(x, x)

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> str:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return ra
        # Deterministic: the lexicographically smaller root wins (stable cluster ids).
        keep, drop = (ra, rb) if ra < rb else (rb, ra)
        self.parent[drop] = keep
        return keep


def _decay(dt: float, tau: float) -> float:
    """Time decay of a relationship on the size of the gap between the two event times.

    v1: a negative gap (allowed only within clock skew, see `_rel`) decays like a positive gap of the same
    size. It used to be clamped to zero, which gave such edges the rule's full weight: more than the same
    gap in the expected order would get.
    """
    return math.exp(-abs(dt) / tau)


def _bigrams(seq: tuple[str, ...]) -> set[tuple[str, str]]:
    return set(zip(seq, seq[1:]))


class CorrelationEngine:
    """Streaming engine. Feed events in (roughly) event-time order with `ingest`."""

    SEQ_LEN = 6

    def __init__(self, baseline: Baseline, config: EngineConfig | None = None,
                 policies: dict[str, SandboxPolicy] | None = None):
        self.baseline = baseline
        self.cfg = config or EngineConfig()
        self.policies = policies or {}
        self.scorer: StreamScorer = baseline.score_stream()
        # The anomaly threshold is chosen on the validation split at training time (see training.py).
        self.notable_thr = baseline.threshold if baseline.calibration else self.cfg.notable_anomaly
        self.events: dict[str, ScoredEvent] = {}
        self.window: deque[str] = deque()
        self.uf = _UnionFind()
        self.clusters: dict[str, Cluster] = {}
        self.edges_by_event: dict[str, list[Relationship]] = defaultdict(list)
        # indices: key -> list of event ids (pruned lazily by time)
        self.idx_resource: dict[str, list[str]] = defaultdict(list)
        self.idx_family: dict[str, list[str]] = defaultdict(list)
        self.idx_credential: dict[str, list[str]] = defaultdict(list)
        self.idx_ip_from_dns: dict[str, list[str]] = defaultdict(list)
        self.idx_conn_ip: dict[str, list[str]] = defaultdict(list)  # network connections by address (late DNS)
        self.idx_pid: dict[str, list[str]] = defaultdict(list)
        self.idx_ppid: dict[str, list[str]] = defaultdict(list)
        self.idx_agent: dict[str, list[str]] = defaultdict(list)
        self.recent_tokens: dict[str, deque[str]] = defaultdict(lambda: deque(maxlen=self.SEQ_LEN))
        self.latest_ts = 0.0
        # Per-event / per-relationship facts that never change once computed (see _impacts).
        self._impact_memo: dict[str, str | None] = {}
        self._edge_impact_memo: dict[str, str | None] = {}
        self._gap_memo: dict[str, bool] = {}
        # Optional stage profiler: set to a dict to accumulate wall seconds per stage (benchmark use only).
        self.timings: dict[str, float] | None = None

    # ------------------------------------------------------------------ public
    def ingest(self, e: Event) -> tuple[ScoredEvent, list[Relationship], Cluster | None]:
        """Process one event. Returns its scores, new relationships and its cluster (if any).

        Idempotent by event id: a second delivery of an id already processed changes nothing (v1; it used to
        be indexed and related a second time once the normaliser's duplicate memory had forgotten it)."""
        if e.event_id in self.events:
            return self.events[e.event_id], [], self.cluster_of(e.event_id)
        tm = self.timings
        t0 = time.perf_counter() if tm is not None else 0.0
        se = self._score(e)
        se.late_by_s = max(0.0, self.latest_ts - e.ts) if self.events else 0.0
        se.arrival = len(self.events) + 1
        self.events[e.event_id] = se
        self.latest_ts = max(self.latest_ts, e.ts)
        self._prune()
        if tm is not None:
            t1 = time.perf_counter()
            tm["score"] = tm.get("score", 0.0) + t1 - t0
            t0 = t1
        rels = self._relate(se)
        self._index(se)
        self.window.append(e.event_id)
        if tm is not None:
            t1 = time.perf_counter()
            tm["relate"] = tm.get("relate", 0.0) + t1 - t0
            t0 = t1

        if not rels and not se.notable:
            return se, [], None
        self.uf.add(e.event_id)
        for r in rels:
            self.uf.add(r.a)
            self.uf.add(r.b)
            self.edges_by_event[r.a].append(r)
            self.edges_by_event[r.b].append(r)
        root = e.event_id
        for r in rels:
            root = self._merge(r.a, r.b)
        root = self.uf.find(e.event_id)
        cluster = self.clusters.setdefault(root, Cluster(id=root))
        cluster.events.add(e.event_id)
        for r in rels:
            if r.id in cluster.edges and cluster.agg is not None:
                cluster.agg.dirty = True  # a replaced edge cannot be folded in incrementally
            cluster.edges[r.id] = r
        if tm is not None:
            t1 = time.perf_counter()
            tm["merge"] = tm.get("merge", 0.0) + t1 - t0
            t0 = t1
        self._rescore(cluster, e.ts)
        if tm is not None:
            tm["rescore"] = tm.get("rescore", 0.0) + time.perf_counter() - t0
        return se, rels, cluster

    def ingest_many(self, events: Iterable[Event]) -> None:
        for e in sorted(events, key=lambda x: x.ts):
            self.ingest(e)

    def cluster_of(self, event_id: str) -> Cluster | None:
        if event_id not in self.uf.parent:
            return None
        return self.clusters.get(self.uf.find(event_id))

    def incidents(self) -> list[Cluster]:
        return [c for c in self.clusters.values()
                if c.classification in (Classification.SUSPECTED, Classification.CONFIRMED)]

    # --------------------------------------------------------------- internals
    def _score(self, e: Event) -> ScoredEvent:
        anomaly = self.scorer.score(e)
        findings = deterministic_findings(e, self.policies)
        novel = e.category != Category.COLLECTOR and self.baseline.is_novel_for_role(e)
        rarity = self.baseline.rarity(e)
        stage = stage_of(e)
        notable = bool(findings) or anomaly >= self.notable_thr or (novel and stage is not None)
        self.recent_tokens[e.agent_id].append(token(e))
        return ScoredEvent(e, anomaly, single_event_severity(e), findings, stage, rarity, novel, notable,
                           tuple(self.recent_tokens[e.agent_id]), e.ts)

    def _prune(self) -> None:
        horizon = self.latest_ts - self.cfg.window_s
        while self.window and self.events[self.window[0]].event.ts < horizon:
            self.window.popleft()

    def _candidates(self, index: dict[str, list[str]], key: str, window: float | None = None,
                    ref_ts: float | None = None) -> list[ScoredEvent]:
        """Earlier events under `key` within `window` of `ref_ts` (the event's own time).

        The window is measured from the event being related, not from the newest event seen: a late
        arrival must still find the partners it had when it happened. Index entries are kept for
        `late_tolerance_s` beyond the window so such partners have not been pruned yet.
        """
        if not key:
            return []
        w = window or self.cfg.window_s
        ids = index.get(key)
        if not ids:
            return []
        keep_from = self.latest_ts - w - self.cfg.late_tolerance_s
        ev = self.events
        live = [i for i in ids if ev[i].ts >= keep_from]
        index[key] = live
        horizon = (self.latest_ts if ref_ts is None else ref_ts) - w
        return [ev[i] for i in live if ev[i].ts >= horizon]

    def _index(self, se: ScoredEvent) -> None:
        e = se.event
        if e.category == Category.COLLECTOR:
            return
        if e.resource:
            self.idx_resource[resource_key(e)].append(e.event_id)
            if se.notable and se.novel:
                self.idx_family[resource_family(e)].append(e.event_id)
        cred = e.metadata.get("credential_id")
        if cred:
            self.idx_credential[str(cred)].append(e.event_id)
        if e.category == Category.DNS:
            for ip in e.metadata.get("resolved", []) or []:
                self.idx_ip_from_dns[str(ip)].append(e.event_id)
        elif e.category == Category.NETWORK:
            self.idx_conn_ip[e.resource.split(":")[0]].append(e.event_id)
        pid = e.metadata.get("pid")
        if pid is not None:
            self.idx_pid[f"{e.host_id}:{pid}"].append(e.event_id)
        ppid = e.metadata.get("ppid")
        if ppid is not None:
            self.idx_ppid[f"{e.host_id}:{ppid}"].append(e.event_id)
        self.idx_agent[e.agent_id].append(e.event_id)

    def _skew(self, a: Event, b: Event) -> float:
        """Clock skew tolerated between two events: their hosts' clocks may differ, one host's clock does not."""
        return self.cfg.same_host_skew_s if a.host_id == b.host_id else self.cfg.skew_s

    def _rel(self, a: ScoredEvent, b: ScoredEvent, rule: str, base: float, basis: str, tau: float,
             **evidence: Any) -> Relationship | None:
        """Relationship a -> b. Callers orient every edge forward in event time; a negative gap is allowed only
        for directional rules whose order the clock skew cannot settle, and is then marked `order_uncertain`."""
        dt = b.event.ts - a.event.ts
        if dt < -self._skew(a.event, b.event) - 1e-9:
            return None  # never a backwards edge beyond the tolerated skew
        strength = base * _decay(dt, tau)
        if strength < self.cfg.min_edge:
            return None
        ev = evidence | {"dt_seconds": round(dt, 3)}
        if dt < 0:
            ev["order_uncertain"] = True
        return Relationship(a.event.event_id, b.event.event_id, rule, strength, basis, tuple(sorted(ev.items())))

    @staticmethod
    def _in_time_order(a: ScoredEvent, b: ScoredEvent) -> tuple[ScoredEvent, ScoredEvent]:
        """(earlier, later) strictly by event time (ties keep the given order). Used by symmetric rules, so an
        edge never points backwards whatever the arrival order."""
        return (a, b) if a.event.ts <= b.event.ts else (b, a)

    def _not_after(self, cands: list[ScoredEvent], e: Event) -> list[ScoredEvent]:
        """Candidates that did not happen after `e` beyond the clock skew between their hosts."""
        return [x for x in cands if x.event.ts <= e.ts + self._skew(x.event, e)]

    def _may_precede(self, a: ScoredEvent, b: ScoredEvent) -> bool:
        """True if `a` can have happened before `b` given the clock skew between their hosts."""
        return a.event.ts <= b.event.ts + self._skew(a.event, b.event)

    def _relate(self, b: ScoredEvent) -> list[Relationship]:
        e = b.event
        if e.category == Category.COLLECTOR:
            return []
        out: dict[str, Relationship] = {}

        def keep(r: Relationship | None) -> None:
            if r is not None and (r.id not in out or out[r.id].strength < r.strength):
                out[r.id] = r

        cfg = self.cfg
        rkey = resource_key(e) if e.resource else ""
        # 1. same object: handoff, permission-enables, or rare shared access
        for a in self._candidates(self.idx_resource, rkey, cfg.identity_window_s, e.ts):
            ae = a.event
            if ae.agent_id == e.agent_id or not (a.notable or b.notable):
                continue
            near = abs(e.ts - ae.ts) <= cfg.window_s
            # Directional rules are oriented by meaning (writer -> reader, permission change -> use) and kept only
            # if that order is possible given the clock skew between the two hosts; symmetric co-access rules are
            # oriented strictly by event time. Arrival order never decides direction.
            w, r = self._in_time_order(a, b)
            for x, y in ((a, b), (b, a)):
                if ((x.event.event_type in WRITE_TYPES and y.event.event_type in READ_TYPES)
                        or (x.event.category == Category.PERMISSION and y.event.category != Category.PERMISSION)):
                    if self._may_precede(x, y):
                        w, r = x, y
                    break
            if w.event.event_type in WRITE_TYPES and r.event.event_type in READ_TYPES:
                # A handoff between roles that normally exchange this family of files is routine.
                expected = 0.25 + 0.75 * r.rarity
                keep(self._rel(w, r, "data_handoff", 0.85 * expected, "observed", cfg.identity_tau_s, resource=e.resource,
                               detail=f"{w.event.agent_id} wrote {e.resource}; {r.event.agent_id} later read it"))
            elif w.event.category == Category.PERMISSION and r.event.category != Category.PERMISSION:
                keep(self._rel(w, r, "permission_enables", 0.80, "observed", cfg.identity_tau_s, resource=e.resource,
                               detail=f"{w.event.agent_id} changed permissions on {e.resource} before "
                                      f"{r.event.agent_id} used it"))
            elif not near:
                continue  # co-access without a handoff is only meaningful close together
            elif e.category == Category.NETWORK and ae.category == Category.NETWORK:
                rare = min(a.rarity, b.rarity)
                keep(self._rel(w, r, "shared_endpoint", 0.55 * (0.3 + 0.7 * rare), "observed", cfg.tau_s,
                               resource=e.resource, rarity=round(rare, 3),
                               detail=f"{w.event.agent_id} and {r.event.agent_id} both contacted {e.resource}"))
            else:
                rare = min(a.rarity, b.rarity)
                keep(self._rel(w, r, "shared_resource", 0.50 * rare, "observed", cfg.tau_s,
                               resource=e.resource, rarity=round(rare, 3),
                               detail=f"{w.event.agent_id} and {r.event.agent_id} both accessed rarely-shared "
                                      f"{e.resource}"))
        # 1b. different objects in the same location that neither role normally uses (inferred)
        if b.notable and b.novel and e.resource:
            for a in self._candidates(self.idx_family, resource_family(e), ref_ts=e.ts):
                ae = a.event
                if ae.agent_id == e.agent_id or resource_key(ae) == rkey:
                    continue
                x, y = self._in_time_order(a, b)
                keep(self._rel(x, y, "colocated_novel_activity", 0.45 * min(a.rarity, b.rarity), "inferred",
                               cfg.handoff_tau_s, family=resource_family(e), a_resource=x.event.resource,
                               resource=y.event.resource,
                               detail=f"{x.event.agent_id} and {y.event.agent_id} both touched "
                                      f"{resource_family(e).split(':', 1)[1]}, a location neither role uses in the baseline"))
        # 2. credential reuse across agents
        cred = str(e.metadata.get("credential_id", "") or "")
        for a in self._candidates(self.idx_credential, cred, cfg.identity_window_s, e.ts):
            if a.event.agent_id != e.agent_id:
                x, y = self._in_time_order(a, b)
                # A deployment identity both roles already use in the baseline is weak evidence.
                routine = self.baseline.credential_shared_normally(cred, role_of(x.event), role_of(y.event))
                keep(self._rel(x, y, "credential_reuse", 0.85 * (0.3 if routine else 1.0), "observed",
                               cfg.identity_tau_s, credential_id=cred, shared_in_baseline=routine,
                               detail=f"credential {cred} seen with {x.event.agent_id} then {y.event.agent_id}"
                                      + (" (both roles use it in the baseline)" if routine else "")))
        # 3. DNS answer followed by a connection to that address. Evaluated when the connection arrives and, for a
        # DNS answer that arrives after the connection it explains (batched resolver logs), when the answer arrives
        # (late-event reconciliation, v1). Either way the edge points from the answer to the later connection.
        if e.category == Category.NETWORK:
            ip = e.resource.split(":")[0]
            for a in self._not_after(self._candidates(self.idx_ip_from_dns, ip, cfg.identity_window_s, e.ts), e):
                keep(self._dns_link(a, b, ip, late=False))
        elif e.category == Category.DNS:
            for ip in {str(x) for x in (e.metadata.get("resolved", []) or [])}:
                for c in self._candidates(self.idx_conn_ip, ip, cfg.identity_window_s, e.ts):
                    if c.event.ts > e.ts - self._skew(e, c.event) and c.event.event_id != e.event_id:
                        keep(self._dns_link(b, c, ip, late=True))
        # 4. process lineage across sandboxes (either the child or, if it arrives late, the parent)
        ppid = e.metadata.get("ppid")
        pid = e.metadata.get("pid")
        iw = cfg.identity_window_s
        pairs = [(a, b) for a in self._candidates(self.idx_pid, f"{e.host_id}:{ppid}", iw, e.ts)] if ppid is not None else []
        if pid is not None:
            pairs += [(b, c) for c in self._candidates(self.idx_ppid, f"{e.host_id}:{pid}", iw, e.ts)]
        for parent, child in pairs:
            pe, ce = parent.event, child.event
            if pe.sandbox_id != ce.sandbox_id or pe.agent_id != ce.agent_id:
                # The process relationship is structural, but the edge joins two *events*: it points forward in
                # event time, and the evidence says which side is the parent process (v1; it used to point from
                # parent to child even when the parent's event came later).
                x, y = self._in_time_order(parent, child)
                keep(self._rel(x, y, "process_lineage", 0.9, "observed", cfg.identity_tau_s,
                               ppid=ce.metadata.get("ppid"), parent_event=pe.event_id, child_event=ce.event_id,
                               detail=f"process in {ce.sandbox_id} is a child of pid {ce.metadata.get('ppid')} "
                                      f"from {pe.sandbox_id}"))
        # 5. same agent's notable steps form its own chain
        if b.notable:
            mine = [x for x in self._candidates(self.idx_agent, e.agent_id, ref_ts=e.ts) if x.notable]
            prev = self._not_after(mine, e)
            if prev:
                a = max(prev, key=lambda x: x.event.ts)  # latest by event time, not by arrival
                keep(self._rel(a, b, "followed", 0.5, "observed", 300.0,
                               detail=f"next notable step by {e.agent_id}"))
            # Late arrival: the agent's next notable step may already be here. Link forward to it (v1); before,
            # a late event could only become the target of a `followed` edge, never its source.
            nxt = [x for x in mine if x.event.ts > e.ts + self._skew(x.event, e)]
            if nxt:
                c = min(nxt, key=lambda x: x.event.ts)
                keep(self._rel(b, c, "followed", 0.5, "observed", 300.0, delivery="late_source",
                               detail=f"next notable step by {e.agent_id} (this step arrived after it)"))
        # 6. similar action sequences on different agents (inferred)
        if b.notable and len(b.seq_tokens) >= 3:
            mine = _bigrams(b.seq_tokens)
            for agent, toks in self.recent_tokens.items():
                if agent == e.agent_id or len(toks) < 3:
                    continue
                theirs = _bigrams(tuple(toks))
                sim = len(mine & theirs) / max(1, len(mine | theirs))
                last = [x for x in self._not_after(self._candidates(self.idx_agent, agent, ref_ts=e.ts), e)
                        if x.notable]
                if sim >= 0.5 and last:
                    keep(self._rel(max(last, key=lambda x: x.event.ts), b, "sequence_similarity", 0.45 * sim, "inferred", cfg.tau_s,
                                   similarity=round(sim, 3),
                                   detail=f"{e.agent_id} repeats {agent}'s recent action sequence"))
        return [r for r in out.values() if r.a != r.b]

    def _dns_link(self, a: ScoredEvent, b: ScoredEvent, ip: str, late: bool) -> Relationship | None:
        """DNS answer `a` (resolving to `ip`) -> connection `b` to that address.

        Strength depends on what the fleet baseline knows about the endpoint (v1):
        * shared infrastructure (the address answers for other names, or 3+ roles reach it): an address match is
          weak evidence; weight 0.15, short decay, so it rarely survives min_edge on its own;
        * never seen in the baseline, across agents, and the connecting agent has no answer of its own for the
          address: the address was most likely passed along. It is treated like any other rare shared value:
          weight 0.7 with the identity horizon (a hand-off can take far longer than tau_s); if two or more other
          agents resolved the address themselves, the name is a fleet-wide lookup and the link is downgraded to the
          "resolved it too" weight even when the connecting agent's own answer has not arrived yet;
        * otherwise the v0.2 behaviour: 0.6 across agents, 0.45 within one agent, decaying with tau_s.
        """
        cfg = self.cfg
        same = a.event.agent_id == b.event.agent_id
        prof = self.baseline.endpoint_profile(a.event.resource, ip)
        own = (not same) and self._has_own_answer(b, ip)
        dt = b.event.ts - a.event.ts
        if not own and not same and prof["unseen"] and self._resolver_count(ip, a.event.agent_id, b) >= 2:
            own = True  # several other agents looked the name up themselves: a fleet-wide lookup, not a hand-off
        if prof["shared_infrastructure"]:
            base, tau, kind = 0.15, cfg.tau_s, "shared_infrastructure"
        elif prof["unseen"] and not same and not own:
            base, tau, kind = 0.7, cfg.identity_tau_s, "unseen_endpoint_passed_on"
        else:
            if dt > cfg.window_s:
                return None
            base, tau, kind = (0.45 if same else (0.3 if own else 0.6)), cfg.tau_s, (
                "connecting_agent_resolved_it_too" if own else "seen_endpoint")
        extra = {"delivery": "late_dns"} if late else {}
        return self._rel(a, b, "dns_resolution", base, "observed", tau, ip=ip, domain=a.event.resource,
                         endpoint=kind, rare_endpoint=kind == "unseen_endpoint_passed_on", **extra,
                         detail=f"{a.event.agent_id} resolved {a.event.resource} to {ip}; {b.event.agent_id} connected to it"
                                + (" (the answer arrived after the connection)" if late else ""))

    def _resolver_count(self, ip: str, source_agent: str, conn: ScoredEvent) -> int:
        """Agents other than the source and the connecting agent with their own answer for `ip` near the connection.

        Under late delivery the connecting agent's own answer may not have arrived yet; if two or more other agents
        resolved the same address independently, the name is being looked up across the fleet (a status page, a
        package mirror) rather than passed from one agent to another."""
        e = conn.event
        others = {d.event.agent_id for d in self._candidates(self.idx_ip_from_dns, ip, self.cfg.window_s, e.ts)}
        others.discard(source_agent)
        others.discard(e.agent_id)
        return len(others)

    def _has_own_answer(self, conn: ScoredEvent, ip: str) -> bool:
        """Did the connecting agent itself receive an answer for `ip` before the connection (within the window)?"""
        e = conn.event
        for d in self._candidates(self.idx_ip_from_dns, ip, self.cfg.window_s, e.ts):
            if d.event.agent_id == e.agent_id and d.event.ts <= e.ts + self._skew(d.event, e):
                return True
        return False

    def _merge(self, x: str, y: str) -> str:
        rx, ry = self.uf.find(x), self.uf.find(y)
        if rx == ry:
            return rx
        keep = self.uf.union(rx, ry)
        drop = ry if keep == rx else rx
        target = self.clusters.setdefault(keep, Cluster(id=keep))
        target.events.update({x, y, rx, ry})
        src = self.clusters.pop(drop, None)
        if src:
            target.events |= src.events
            fresh = not target.edges
            if any(k in target.edges for k in src.edges) and target.agg is not None:
                target.agg.dirty = True
            target.edges.update(src.edges)
            if fresh and src.agg is not None and not src.agg.dirty:
                # same edges in the same order: the source's aggregates describe the target exactly
                src.agg.edges = target.edges
                target.agg = src.agg
            if src.crossed_at_event_ts is not None:
                target.crossed_at_event_ts = min(src.crossed_at_event_ts,
                                                 target.crossed_at_event_ts or src.crossed_at_event_ts)
        return keep

    def _rescore(self, c: Cluster, now_ts: float) -> None:
        members = sorted((self.events[i] for i in c.events), key=lambda s: s.ts)
        c.first_ts = members[0].ts
        c.agents = sorted({m.event.agent_id for m in members})
        # Combined evidence: noisy-OR over relationships; same-agent links count half.
        agg = self._edge_aggregates(c)
        cross_ends = agg.cross_ends
        evidence = 1.0 - agg.miss
        # Stage progression is measured on evidential events only: those that carry a cross-agent
        # link or are notable themselves. Routine steps of one agent that merely joined the cluster
        # through a weak link do not make a chain.
        evidential = [m for m in members if m.notable or m.event.event_id in cross_ends]
        idx = [STAGES.index(m.stage) for m in evidential if m.stage]
        c.stages = []
        for m in evidential:
            if m.stage and m.stage not in c.stages:
                c.stages.append(m.stage)
        progression = _longest_increasing(idx)
        # A coordinated chain needs the cross-agent part to add an ordered stage: if one agent alone
        # already shows the whole progression, the other agents are context, not co-actors.
        by_agent: dict[str, list[int]] = defaultdict(list)
        for m in evidential:
            if m.stage:
                by_agent[m.event.agent_id].append(STAGES.index(m.stage))
        solo = max((_longest_increasing(v) for v in by_agent.values()), default=0)
        c.impact = self._impacts(evidential, c)
        top = sorted((m.anomaly for m in members), reverse=True)[:5]
        anomaly_mass = sum(top) / len(top) if top else 0.0
        breadth = min(1.0, (len(c.agents) - 1) / 2)
        prog = min(1.0, max(0, progression - 1) / 3)
        c.breakdown = {"evidence": round(evidence, 4), "progression": round(prog, 4),
                       "breadth": round(breadth, 4), "anomaly": round(anomaly_mass, 4),
                       "stages_in_order": progression, "single_agent_stages": solo,
                       "impact_indicators": len(c.impact)}
        c.score = round(0.45 * evidence + 0.25 * prog + 0.15 * breadth + 0.15 * anomaly_mass, 4)

        violations = any(f.kind in ("policy_violation", "sandbox_boundary") for m in members for f in m.findings)
        cfg = self.cfg
        handoff_then_impact = self._handoff_then_impact(c)
        if c.classification == Classification.CONFIRMED:
            pass  # human decision is never overwritten
        elif (len(c.agents) >= 2 and progression >= cfg.min_progression and c.score >= cfg.suspect_score and c.impact
              and (progression > solo or agg.identity_cross or agg.shared_egress)):
            # v1: the cross-agent part must add an ordered stage beyond what one agent shows alone, unless an
            # observed identity link (hand-off, credential, lineage, passed-on endpoint) joins the agents, or two
            # agents reached the same destination that is unusual for both. One agent's full progression plus
            # others that merely touched the same files is that agent's activity.
            c.classification = Classification.SUSPECTED
        elif handoff_then_impact and progression >= 2 and c.score >= cfg.related_score:
            # Incomplete chain: fewer ordered stages than min_progression, but an observed identity link
            # between agents and then an impact on the receiving side. Raised and labelled partial.
            c.classification = Classification.SUSPECTED
        elif violations:
            c.classification = Classification.VIOLATION
        elif len(c.events) >= 2 and (c.score >= cfg.related_score or c.edges):
            c.classification = Classification.RELATED
        else:
            c.classification = Classification.ISOLATED
        self._chain_label(c, progression, members)
        if c.classification == Classification.SUSPECTED and c.crossed_at_event_ts is None:
            c.crossed_at_event_ts = now_ts
        multi_stage = len(c.agents) >= 2 and progression >= cfg.min_progression and c.score >= cfg.suspect_score
        c.notes = ([] if c.impact or not multi_stage else
                   ["Coordinated multi-agent activity with no impact indicator (no unusual external destination, "
                    "sensitive data, policy finding, unshared credential reuse or cross-sandbox process lineage). "
                    "This pattern fits a planned operation such as a configuration rollout; it is kept as related "
                    "activity and is raised if an impact indicator joins it."])

    def _edge_aggregates(self, c: Cluster) -> _EdgeAgg:
        agg = c.agg
        if agg is None or agg.dirty or agg.edges is not c.edges or agg.n > len(c.edges):
            agg = c.agg = _EdgeAgg(c.edges)
        if agg.n < len(c.edges):
            for r in islice(c.edges.values(), agg.n, None):
                cross = self.events[r.a].event.agent_id != self.events[r.b].event.agent_id
                if cross:
                    agg.cross += 1
                    agg.cross_ends |= {r.a, r.b}
                    if r.basis == "observed" and is_identity(r):
                        agg.identity_cross.append(r)
                if not is_identity(r) and (r.rule in GROUPED_RULES if cross else r.rule in GROUPED_SAME_AGENT):
                    x, y = sorted((self.events[r.a].event.agent_id, self.events[r.b].event.agent_id))
                    key = (r.rule, x, y)
                    w = r.strength if cross else r.strength * 0.5
                    old = agg.groups.get(key, 0.0)
                    if w > old:  # strengths stay below 1 (base weights <= 0.9)
                        agg.groups[key] = w
                        agg.miss *= (1.0 - w) / (1.0 - old)
                else:
                    agg.miss *= 1.0 - (r.strength if cross else r.strength * 0.5)
                imp = self._edge_impact(r)
                if imp is not None:
                    agg.impacts.append(imp)
                if cross and r.rule == "shared_endpoint" and not agg.shared_egress:
                    ea, eb = self.events[r.a], self.events[r.b]
                    agg.shared_egress = (ea.stage == "egress" and eb.stage == "egress"
                                         and self._event_impact(ea) is not None and self._event_impact(eb) is not None)
            agg.n = len(c.edges)
        return agg

    def _handoff_then_impact(self, c: Cluster) -> list[str]:
        """Observed cross-agent identity links followed by an impact on the receiving agent, at or after it."""
        # v1: a tool outside the sandbox allow-list is a boundary note, not a consequence, for the partial-chain
        # path: readers of a published dataset that then run an unlisted training tool are not a hand-off chain.
        impact_ids = {i.split(":", 1)[0] for i in c.impact}
        impact_ids = {i for i in impact_ids if not self._tool_boundary_only(i)}
        # Per agent, its two latest impacts (ts, event id): enough to answer "is there an impact by the
        # receiver, other than the receiving event itself, at or after it" without scanning all impacts.
        latest: dict[str, list[tuple[float, str]]] = {}
        for i in impact_ids:
            if i in self.events:
                se = self.events[i]
                top = latest.setdefault(se.event.agent_id, [])
                top.append((se.ts, i))
                top.sort(reverse=True)
                del top[2:]
        out = []
        for r in self._edge_aggregates(c).identity_cross:
            b = self.events[r.b]
            # the impact must be a further act by the receiver, not the hand-off itself (reading a rotated key)
            cands = [ts for ts, i in latest.get(b.event.agent_id, ()) if i != r.b]
            if cands and cands[0] >= b.ts - self.cfg.skew_s:
                out.append(r.id)
        return out

    def _chain_label(self, c: Cluster, progression: int, members: list[ScoredEvent]) -> None:
        agg = self._edge_aggregates(c)
        cross, observed = agg.cross, agg.identity_cross
        if len(c.agents) >= 2 and progression >= self.cfg.min_progression and observed:
            c.chain_status = "confirmed_observed"
        elif len(c.agents) >= 2 and observed:
            c.chain_status = "partially_observed"
        elif cross:
            c.chain_status = "inferred"
        else:
            c.chain_status = "unverified_hypothesis"
        seen = set(c.stages)
        lo = min((STAGES.index(x) for x in seen), default=None)
        hi = max((STAGES.index(x) for x in seen), default=None)
        missing = [f"stage {x} not observed" for x in STAGES[lo:hi + 1] if x not in seen] if lo is not None else []
        gaps = sorted({m.event.agent_id for m in members if self._reports_gap(m)})
        c.unobserved = missing + [f"telemetry gap reported for {a}: events may be missing, not absent"
                                  for a in gaps]

    def _impacts(self, evidential: list[ScoredEvent], c: Cluster) -> list[str]:
        """Observed facts that give a chain consequence. Without one, coordination alone is not raised.

        Each fact depends only on one event or one relationship, never on the rest of the cluster, so it
        is computed once and memoised (v0.2: rescoring a large cluster no longer re-runs path matching
        for every member on every new event). Results are identical to computing them afresh.
        """
        out = [x for m in evidential if (x := self._event_impact(m)) is not None]
        out += self._edge_aggregates(c).impacts
        return sorted(set(out))

    def _event_impact(self, m: ScoredEvent) -> str | None:
        key = m.event.event_id
        if key in self._impact_memo:
            return self._impact_memo[key]
        e = m.event
        unusual = m.novel or m.rarity >= 0.5
        # A read of a non-sensitive file outside the allow-list is a boundary note, not an impact
        # (sensitive reads are covered below); writes, egress, tools and violations are.
        plain_read = e.category == Category.FILE and e.event_type not in WRITE_TYPES
        res: str | None = None
        if any(f.kind in ("policy_violation", "integrity") or (f.kind == "sandbox_boundary" and not plain_read)
               for f in m.findings):
            res = f"{e.event_id}: policy finding on {e.agent_id}"
        elif m.stage == "egress" and unusual:
            res = f"{e.event_id}: {e.agent_id} reached {e.resource}, unusual for its role"
        elif (e.category == Category.FILE and is_sensitive_path(e.resource)
              and (unusual or m.severity >= Severity.HIGH)):
            res = f"{e.event_id}: {e.agent_id} touched sensitive {e.resource}"
        elif m.stage == "privilege" and m.severity >= Severity.HIGH:
            res = f"{e.event_id}: {e.agent_id} granted broad permissions on {e.resource}"
        self._impact_memo[key] = res
        return res

    def _edge_impact(self, r: Relationship) -> str | None:
        if r.id in self._edge_impact_memo:
            return self._edge_impact_memo[r.id]
        ev = dict(r.evidence)
        res: str | None = None
        if r.rule == "process_lineage":
            res = f"{r.b}: process started across a sandbox boundary"
        elif r.rule == "credential_reuse" and not ev.get("shared_in_baseline"):
            # Theft looks like a credential with established owners turning up in another role. A credential
            # the baseline never saw is newly provisioned (e.g. a deployment identity): evidence of a
            # relationship, but not by itself a consequence.
            owners = self.baseline.credential_roles.get(str(ev.get("credential_id")), set())
            user_role = role_of(self.events[r.b].event)
            if owners and user_role not in owners:
                res = (f"{r.b}: credential {ev.get('credential_id')} used by role {user_role}, "
                       f"outside its baseline owners ({', '.join(sorted(owners))})")
        self._edge_impact_memo[r.id] = res
        return res

    def _tool_boundary_only(self, event_id: str) -> bool:
        se = self.events.get(event_id)
        if se is None or se.event.category != Category.TOOL:
            return False
        kinds = {f.kind for f in se.findings}
        return kinds == {"sandbox_boundary"}

    def _reports_gap(self, m: ScoredEvent) -> bool:
        key = m.event.event_id
        if key not in self._gap_memo:
            self._gap_memo[key] = any(f.kind in ("telemetry_gap", "collector_silent") for f in m.findings)
        return self._gap_memo[key]

    # ------------------------------------------------------------ explanation
    def severity_of(self, c: Cluster) -> Severity:
        if c.classification not in (Classification.SUSPECTED, Classification.CONFIRMED):
            worst = max((self.events[i].severity for i in c.events), default=Severity.INFO)
            return min(worst, Severity.MEDIUM) if c.classification != Classification.VIOLATION else Severity.HIGH
        stages = c.breakdown.get("stages_in_order", 0)
        has_egress = "egress" in c.stages
        if c.score >= 0.80 and stages >= 4 and has_egress:
            return Severity.CRITICAL
        if c.score >= 0.70 or has_egress:
            return Severity.HIGH
        return Severity.MEDIUM


def _longest_increasing(seq: list[int]) -> int:
    """Length of the longest strictly increasing subsequence (stage progression)."""
    import bisect

    tails: list[int] = []
    for x in seq:
        i = bisect.bisect_left(tails, x)
        if i == len(tails):
            tails.append(x)
        else:
            tails[i] = x
    return len(tails)


def baseline_alerts(scored: Iterable[ScoredEvent], threshold: Severity = Severity.HIGH) -> list[ScoredEvent]:
    """What a conventional single-event monitor would alert on."""
    return [s for s in scored if s.severity >= threshold]


__all__ = ["CorrelationEngine", "EngineConfig", "Classification", "Cluster", "Relationship",
           "ScoredEvent", "baseline_alerts", "is_external"]
