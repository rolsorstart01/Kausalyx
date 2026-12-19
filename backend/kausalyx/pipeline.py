"""Ingest pipeline: normalise -> score/correlate -> provisional incidents.

Also runs the collector watchdog: if a collector that was reporting goes quiet
while the rest of the fleet keeps reporting, a `collector_silent` meta-event is
raised, because missing telemetry must be visible, not silently absent.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .anomaly import Baseline
from .correlation import Classification, Cluster, CorrelationEngine, EngineConfig, ScoredEvent
from .normalize import Normaliser
from .policy import SandboxPolicy
from .schema import Category, Event


@dataclass
class IncidentState:
    id: str
    event_ids: set[str]
    classification: str
    score: float
    severity: str
    first_event_ts: float
    detected_event_ts: float
    detected_wall: float
    agents: list[str]
    version: int = 1


@dataclass
class IngestResult:
    status: str
    reason: str = ""
    scored: list[ScoredEvent] = field(default_factory=list)
    incidents_changed: list[IncidentState] = field(default_factory=list)
    incidents_created: list[str] = field(default_factory=list)
    content_hashes: dict[str, str] = field(default_factory=dict)  # event id -> content hash (normalised events only)


class Pipeline:
    def __init__(self, baseline: Baseline, config: EngineConfig | None = None,
                 policies: dict[str, SandboxPolicy] | None = None, collector_keys: dict[str, bytes] | None = None,
                 allow_replay: bool = False, silence_s: float = 240.0, known=None, max_age_s: float | None = None,
                 anchors: dict[str, str] | None = None):
        self.normaliser = Normaliser(collector_keys, allow_replay=allow_replay, known=known, max_age_s=max_age_s)
        self.engine = CorrelationEngine(baseline, config, policies)
        self.silence_s = silence_s
        self.incidents: dict[str, IncidentState] = {}
        self._event_incident: dict[str, str] = {}
        self._collector_last: dict[str, tuple[float, Event]] = {}
        self._silenced: set[str] = set()
        self._next = 1
        # v1: anchor event id -> incident id, from storage; a new incident containing an anchor reuses its id
        self.anchors: dict[str, str] = dict(anchors or {})
        for iid in self.anchors.values():
            if iid.startswith("KX-") and iid[3:].isdigit():
                self._next = max(self._next, int(iid[3:]) + 1)
        self.stats = {"accepted": 0, "duplicate": 0, "rejected": 0}

    # ----------------------------------------------------------------- ingest
    @property
    def timings(self) -> dict[str, float] | None:
        """Optional stage profiler (wall seconds per stage). None (the default) disables it."""
        return self.engine.timings

    @timings.setter
    def timings(self, value: dict[str, float] | None) -> None:
        self.engine.timings = value

    def ingest_raw(self, raw: dict[str, Any], fmt: str = "native", simulated: bool = False) -> IngestResult:
        tm = self.engine.timings
        t0 = time.perf_counter() if tm is not None else 0.0
        res = self.normaliser.normalise(raw, fmt, simulated)
        if tm is not None:
            tm["normalise"] = tm.get("normalise", 0.0) + time.perf_counter() - t0
        self.stats[res.status] = self.stats.get(res.status, 0) + 1
        if res.event is None:
            return IngestResult(res.status, res.reason)
        out = IngestResult("accepted")
        if res.content_hash:
            out.content_hashes[res.event.event_id] = res.content_hash
        for ev in [*res.derived, res.event, *self._watchdog(res.event)]:
            self._process(ev, out)
        return out

    def ingest_event(self, ev: Event) -> IngestResult:
        out = IngestResult("accepted")
        self._process(ev, out)
        return out

    def _process(self, ev: Event, out: IngestResult) -> None:
        se, _rels, cluster = self.engine.ingest(ev)
        out.scored.append(se)
        if cluster is not None:
            tm = self.engine.timings
            t0 = time.perf_counter() if tm is not None else 0.0
            inc, created = self._track(cluster)
            if tm is not None:
                tm["incident"] = tm.get("incident", 0.0) + time.perf_counter() - t0
            if inc is not None:
                out.incidents_changed.append(inc)
                if created:
                    out.incidents_created.append(inc.id)

    def _watchdog(self, ev: Event) -> list[Event]:
        inst = ev.metadata.get("collector_instance")
        derived: list[Event] = []
        if inst:
            self._collector_last[str(inst)] = (ev.ts, ev)
            self._silenced.discard(str(inst))
        for name, (last_ts, last_ev) in list(self._collector_last.items()):
            if name in self._silenced or ev.ts - last_ts < self.silence_s:
                continue
            self._silenced.add(name)
            derived.append(Event(
                event_id=f"silent-{uuid.uuid4().hex[:12]}",
                timestamp=datetime.fromtimestamp(ev.ts, tz=timezone.utc),
                agent_id=last_ev.agent_id, workload_id=last_ev.workload_id, sandbox_id=last_ev.sandbox_id,
                host_id=last_ev.host_id, category=Category.COLLECTOR, event_type="collector_silent",
                resource=name, action="silence_detected",
                observed=f"collector {name} sent nothing for {ev.ts - last_ts:.0f}s while others reported",
                source="kausalyx-watchdog", metadata={"last_seen": last_ts, "silence_s": ev.ts - last_ts},
                simulated=ev.simulated))
        return derived

    # -------------------------------------------------------------- incidents
    def _track(self, c: Cluster) -> tuple[IncidentState | None, bool]:
        existing = {self._event_incident[e] for e in c.events if e in self._event_incident}
        if not existing and c.classification not in (Classification.SUSPECTED, Classification.CONFIRMED):
            return None, False
        sev = self.engine.severity_of(c).label
        if existing:
            keep = sorted(existing)[0]
            inc = self.incidents[keep]
            for other in sorted(existing)[1:]:  # two provisional incidents turned out to be one
                inc.event_ids |= self.incidents.pop(other).event_ids
            inc.event_ids |= c.events
            inc.classification, inc.score, inc.severity, inc.agents = c.classification, c.score, sev, c.agents
            inc.first_event_ts = min(inc.first_event_ts, c.first_ts)
            inc.version += 1
            created = False
        else:
            anchored = sorted({self.anchors[e] for e in c.events if e in self.anchors} - self.incidents.keys())
            iid = anchored[0] if anchored else f"KX-{self._next:04d}"
            if not anchored:
                self._next += 1
            inc = IncidentState(id=iid, event_ids=set(c.events), classification=c.classification,
                                score=c.score, severity=sev, first_event_ts=c.first_ts,
                                detected_event_ts=c.crossed_at_event_ts or self.engine.latest_ts,
                                detected_wall=time.time(), agents=c.agents)
            self.incidents[inc.id] = inc
            created = True
        for e in inc.event_ids:
            self._event_incident[e] = inc.id
        return inc, created

    def incident_cluster(self, incident_id: str) -> Cluster | None:
        inc = self.incidents.get(incident_id)
        if not inc:
            return None
        return self.engine.cluster_of(next(iter(inc.event_ids)))

    def mark_confirmed(self, incident_id: str) -> None:
        c = self.incident_cluster(incident_id)
        if c:
            c.classification = Classification.CONFIRMED
            self.incidents[incident_id].classification = Classification.CONFIRMED
