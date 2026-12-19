"""Application service: ties persistence, the ingest pipeline, alerting, response and live updates together.

The correlation engine keeps its working state in memory; the durable record is the `events` table.
On start-up every stored event is replayed through the engine in time order, which rebuilds the same
clusters and the same incident ids (incident numbering is deterministic given the event order).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import integrity, simulator
from .alerting import LEVELS, Notifier
from .analyst import run_analyst
from .correlation import EngineConfig, ScoredEvent
from .db import Database
from .graph import build_graph
from .pipeline import IncidentState, IngestResult, Pipeline
from .policy import SandboxPolicy
from .reconstruct import reconstruct
from .response import CLOSED_STATUSES, Workflow, make_adapter
from .schema import Event, Severity
from .training import load_or_train

log = logging.getLogger("kausalyx.service")
MAX_SUBSCRIBER_BACKLOG = 2000


MAX_WS_SUBSCRIBERS = 64


class Subscriber:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(MAX_SUBSCRIBER_BACKLOG)
        self.lagged = asyncio.Event()  # set when the client fell behind and messages were dropped


class Hub:
    """Fan-out of live updates to WebSocket subscribers.

    v1: every message carries a hub sequence number. A client that falls MAX_SUBSCRIBER_BACKLOG messages behind is
    not dropped silently: it is marked lagged, its socket is closed with code 4409 once it has drained what it
    has, and the client reloads state from the REST API on reconnect. The number of subscribers is capped."""

    def __init__(self) -> None:
        self.subscribers: set[Subscriber] = set()
        self.seq = 0
        self.dropped_clients = 0
        self.loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        """Ingest runs in worker threads; asyncio queues may only be touched from the event loop's thread."""
        self.loop = loop

    def subscribe(self) -> Subscriber | None:
        if len(self.subscribers) >= MAX_WS_SUBSCRIBERS:
            return None
        sub = Subscriber()
        self.subscribers.add(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        self.subscribers.discard(sub)

    def publish(self, msg: dict[str, Any]) -> None:
        loop = self.loop
        if loop is not None and loop.is_running():
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is not loop:
                loop.call_soon_threadsafe(self._publish, msg)
                return
        self._publish(msg)

    def _publish(self, msg: dict[str, Any]) -> None:
        self.seq += 1
        msg = {**msg, "seq": self.seq}
        for sub in list(self.subscribers):
            try:
                sub.queue.put_nowait(msg)
            except asyncio.QueueFull:  # slow client: stop feeding it and tell it to resynchronise
                self.subscribers.discard(sub)
                sub.lagged.set()
                self.dropped_clients += 1


def event_view(se: ScoredEvent) -> dict[str, Any]:
    return se.event.to_row() | se.summary()


class Service:
    def __init__(self, settings: Any):
        self.settings = settings
        self.data_dir = Path(settings.db_path).parent
        self.db = Database(settings.db_path)
        self.baseline = load_or_train()
        self.hub = Hub()
        self.collectors: dict[str, dict[str, Any]] = {}  # collector_instance -> health; rebuilt from live traffic
        self.notifier = Notifier(self.db, settings.smtp_host, settings.smtp_port, settings.smtp_from)
        self.workflow = Workflow(self.db, make_adapter(settings.isolation_adapter, self.db, self.data_dir))
        self._notified: dict[str, str] = {}
        self.notify_queue: asyncio.Queue[tuple[str, str]] | None = None
        self.demo_task: asyncio.Task[Any] | None = None
        self.demo_state: dict[str, Any] = {"running": False}
        self._seed_config()
        self.rebuild()

    # ---------------------------------------------------------------- config
    def _seed_config(self) -> None:
        if self.db.get_config("policies") is None:
            self.db.set_config("policies", simulator.DEFAULT_POLICIES)
        if self.db.get_config("engine") is None:
            self.db.set_config("engine", asdict(EngineConfig()))
        if self.db.get_config("destinations") is None:
            self.db.set_config("destinations", self.notifier.destinations())

    def policies(self) -> dict[str, SandboxPolicy]:
        return {p["sandbox_id"]: SandboxPolicy.from_dict(p) for p in self.db.get_config("policies", [])}

    def rebuild(self) -> None:
        """Fresh pipeline from current config, then replay stored events."""
        self.pipeline = Pipeline(self.baseline, EngineConfig.from_dict(self.db.get_config("engine", {})),
                                 self.policies(), self.settings.collector_keys, allow_replay=self.settings.allow_replay,
                                 known=self.db.known_event, max_age_s=self.settings.max_event_age_s or None,
                                 anchors={r["anchor_event"]: r["incident_id"]
                                          for r in self.db.all("SELECT incident_id, anchor_event FROM incident_anchors")})
        self._seq = self.db.next_ingest_seq()
        n = 0
        for body in self.db.iter_events():
            ev = Event.model_validate(body)
            self.pipeline.normaliser._remember(self.pipeline.normaliser._seen_ids, ev.event_id)
            seq, inst = ev.metadata.get("seq"), ev.metadata.get("collector_instance")
            if isinstance(seq, int) and inst:  # v1: rebuild the sequence ledger so replay refusal survives a restart
                self.pipeline.normaliser.sequences.observe(f"{ev.source}/{inst}", seq)
            self.pipeline.ingest_event(ev)
            n += 1
        for row in self.db.all("SELECT id FROM incidents WHERE confirmed=1"):
            if row["id"] in self.pipeline.incidents:
                self.pipeline.mark_confirmed(row["id"])
        self._notified = {i.id: i.severity for i in self.pipeline.incidents.values()}
        for inc in self.pipeline.incidents.values():  # backfill anchors for databases from before v1
            self._anchor(inc)
        log.info("replayed %d events, %d incidents", n, len(self.pipeline.incidents))

    def _anchor(self, inc: IncidentState) -> None:
        eng = self.pipeline.engine.events
        first = min((e for e in inc.event_ids if e in eng), key=lambda e: (eng[e].ts, eng[e].arrival), default=None)
        if first is not None:
            self.db.execute("INSERT OR IGNORE INTO incident_anchors(incident_id, anchor_event, created_at) VALUES (?,?,?)",
                            (inc.id, first, time.time()))
            self.pipeline.anchors.setdefault(first, inc.id)

    # ---------------------------------------------------------------- ingest
    def ingest(self, raws: list[dict[str, Any]], fmt: str = "native", simulated: bool = False) -> dict[str, Any]:
        """Ingest one request's events. v1: one lock and one database transaction per request. Requests are
        processed one at a time (the engine is not thread-safe), stored events and engine state change together,
        and live updates are published only after the commit. If the database write fails (disk full, I/O
        error) the transaction is rolled back and the engine is rebuilt from what is stored, so memory never
        holds events the database does not."""
        outbox: list[dict[str, Any]] = []
        with self.db.lock:
            # checked under the write lock, so a live request and a demo (or a reset) cannot interleave
            if self.store_holds(simulated=not simulated):
                raise StoreMixError(
                    "this event store holds live telemetry; demos run only on a store without live events"
                    if simulated else
                    "this event store holds simulated demo data; live telemetry is refused until an operator "
                    "empties it (python -m kausalyx.admin clear-demo) or the collector is pointed at a separate "
                    "instance")
            self.db.execute("BEGIN IMMEDIATE")
            try:
                out = self._ingest_locked(raws, fmt, simulated, outbox)
                self.db.execute("COMMIT")
                if out["counts"]["accepted"]:
                    self._note_stored(simulated)
            except Exception:
                self.db.execute("ROLLBACK")
                log.exception("ingest failed; rolled back and rebuilding the engine from stored events")
                self.rebuild()
                raise
        for m in outbox:
            if "__notify__" in m:
                self.enqueue_notification(*m["__notify__"])
            else:
                self.hub.publish(m)
        return out

    # ---------------------------------------------------------------- data management (v1)
    def apply_retention(self, days: float, actor: str = "system") -> dict[str, Any]:
        """Delete telemetry older than `days` that is not part of any incident, and raw ingest records older than
        `days`. Incident events are never removed by retention (an incident's evidence stays complete); incident
        ids stay stable through their anchors. The engine is rebuilt from what remains."""
        if days < 1:
            raise ValueError("retention must keep at least one day")
        cutoff = time.time() - days * 86400
        with self.db.lock:
            members = {e for inc in self.pipeline.incidents.values() for e in inc.event_ids}
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self.db.execute("CREATE TEMP TABLE IF NOT EXISTS keep_events(event_id TEXT PRIMARY KEY)")
                self.db.execute("DELETE FROM keep_events")
                self.db.conn.executemany("INSERT OR IGNORE INTO keep_events VALUES (?)", [(e,) for e in members])
                ev = self.db.execute("DELETE FROM events WHERE ts < ? AND event_id NOT IN (SELECT event_id FROM keep_events)",
                                     (cutoff,)).rowcount
                raw = self.db.execute("DELETE FROM raw_ingest WHERE received < ?", (cutoff,)).rowcount
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
            self.db.audit(actor, "retention", None, {"days": days, "cutoff": cutoff, "events_deleted": ev,
                                                     "raw_ingest_deleted": raw, "incident_events_kept": len(members)})
            self.rebuild()
        return {"cutoff": cutoff, "events_deleted": ev, "raw_ingest_deleted": raw, "incident_events_kept": len(members)}

    def backup(self, dest: Path, actor: str = "system") -> dict[str, Any]:
        """Consistent online copy with SQLite's backup API, checked with PRAGMA integrity_check."""
        out = self.db.backup_to(dest)
        self.db.audit(actor, "backup", None, {"path": str(dest), **out})
        return out

    def enqueue_notification(self, incident_id: str, reason: str) -> None:
        """Thread-safe: hand a notification to the async worker (asyncio queues belong to the loop's thread)."""
        q, loop = self.notify_queue, self.hub.loop
        if q is None:
            return
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(q.put_nowait, (incident_id, reason))
        else:
            q.put_nowait((incident_id, reason))

    def _ingest_locked(self, raws: list[dict[str, Any]], fmt: str, simulated: bool,
                       outbox: list[dict[str, Any]]) -> dict[str, Any]:
        counts = {"accepted": 0, "duplicate": 0, "rejected": 0}
        reasons: list[str] = []
        for raw in raws:
            if (self.settings.require_signatures and not simulated and isinstance(raw, dict)
                    and str(raw.get("source", "")) not in self.settings.collector_keys):
                res = IngestResult("rejected", "unsigned source not accepted (KX_REQUIRE_SIGNATURES=1)")
            elif (self.settings.require_signatures and not simulated and isinstance(raw, dict)
                    and not integrity.verify(raw, self.settings.collector_keys[str(raw.get("source", ""))])):
                # kept in raw_ingest below as evidence, but never correlated
                res = IngestResult("rejected", "signature missing or invalid for a keyed source")
            else:
                res = self.pipeline.ingest_raw(raw, fmt, simulated)
            counts[res.status] = counts.get(res.status, 0) + 1
            self.db.execute("INSERT INTO raw_ingest(received, fmt, simulated, status, reason, body) VALUES (?,?,?,?,?,?)",
                            (time.time(), fmt, int(simulated), res.status, res.reason, json.dumps(raw, default=str)[:20000]))
            if res.status != "accepted":
                if len(reasons) < 20:
                    reasons.append(f"{raw.get('event_id', '?') if isinstance(raw, dict) else '?'}: {res.reason}")
                continue
            self._after_ingest(res, outbox)
        return {"counts": counts, "reasons": reasons}

    def _track_collector(self, e: Any) -> None:
        if e.event_type == "telemetry_gap":
            inst = str(e.metadata.get("stream", "")).split("/", 1)[-1]
            c = self.collectors.setdefault(inst, {"instance": inst})
            c["missing_events"] = c.get("missing_events", 0) + int(e.metadata.get("missing", 0))
            return
        inst = e.metadata.get("collector_instance")
        if not inst:
            return
        if str(inst) not in self.collectors and not self.db.one(
                "SELECT 1 FROM audit_log WHERE action='collector_registered' AND target=?", (str(inst),)):
            self.db.audit("system", "collector_registered", str(inst),
                          {"source": e.source, "host_id": e.host_id, "integrity": e.integrity.value})
        c = self.collectors.setdefault(str(inst), {"instance": str(inst)})
        c.update(source=e.source, host_id=e.host_id, last_seen=e.ts, integrity=e.integrity.value)
        if e.event_type == "collector_heartbeat":
            c.update(capabilities=e.metadata.get("capabilities", {}), counters=e.metadata.get("counters", {}),
                     heartbeat_s=e.metadata.get("heartbeat_s"), agents=e.metadata.get("agents", []),
                     last_heartbeat=e.ts, delivery=e.metadata.get("delivery"), version=e.metadata.get("version"),
                     platform=e.metadata.get("platform"), collector_config=e.metadata.get("config"))

    def collector_health(self) -> list[dict[str, Any]]:
        """What each collector reported, whether it is still reporting and what it says it cannot see."""
        now = time.time()
        silent = {str(n) for n in self.pipeline._silenced}
        out = []
        for c in self.collectors.values():
            age = now - c["last_seen"] if "last_seen" in c else None
            limit = 3 * float(c.get("heartbeat_s") or 60)
            status = ("silent" if c["instance"] in silent else "stale" if age is None or age > limit else "reporting")
            seq = self._sequence_health(c)
            hb = c.get("last_heartbeat")
            dl = c.get("delivery") or {}
            out.append(c | {"age_s": None if age is None else round(age, 1), "status": status,
                            "heartbeat_age_s": None if hb is None else round(now - hb, 1),
                            "queue_depth": dl.get("queue_depth"), "delivery_failures": dl.get("delivery_failures"),
                            "reconnect_state": ("delivering" if dl.get("connected") else "retrying"
                                                if dl.get("connected") is False else "unknown"),
                            "missing_events": c.get("missing_events", 0),
                            # of the reported missing numbers, how many later arrived and how many still have not
                            "late_filled_events": seq["late_filled"], "still_missing_events": seq["outstanding"],
                            "declares_capabilities": bool(c.get("capabilities"))})
        return sorted(out, key=lambda c: c["instance"])

    def _sequence_health(self, c: dict[str, Any]) -> dict[str, int]:
        st = self.pipeline.normaliser.sequences.streams.get(f"{c.get('source')}/{c['instance']}")
        return {"late_filled": st.late_filled if st else 0, "outstanding": len(st.outstanding) if st else 0}

    def _after_ingest(self, res: IngestResult, outbox: list[dict[str, Any]]) -> None:
        for se in res.scored:
            e = se.event
            self._track_collector(e)
            self.db.execute("INSERT OR IGNORE INTO events(event_id, ts, agent_id, host_id, category, severity, anomaly, "
                            "notable, simulated, body, ingest_seq, content_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (e.event_id, e.ts, e.agent_id, e.host_id, e.category.value, se.severity.label,
                             se.anomaly, int(se.notable), int(e.simulated), e.model_dump_json(), self._seq,
                             res.content_hashes.get(e.event_id)))
            self._seq += 1
            outbox.append({"type": "event", "event": event_view(se)})
        for inc in {i.id: i for i in res.incidents_changed}.values():
            self.workflow.ensure(inc.id)
            if inc.id in res.incidents_created:
                self._anchor(inc)
            created = inc.id in res.incidents_created
            outbox.append({"type": "incident_created" if created else "incident_updated",
                           "incident": self.incident_summary(inc)})
            prev = self._notified.get(inc.id)
            if prev is None or LEVELS.index(inc.severity) > LEVELS.index(prev):
                self._notified[inc.id] = inc.severity
                outbox.append({"__notify__": (inc.id, "created" if prev is None else f"severity raised to {inc.severity}")})

    async def notification_worker(self) -> None:
        self.notify_queue = asyncio.Queue()
        while True:
            inc_id, reason = await self.notify_queue.get()
            try:
                recs = await asyncio.to_thread(self.notify, inc_id, reason)
                for r in recs:
                    self.hub.publish({"type": "notification", "notification": {k: v for k, v in r.items() if k != "payload"}})
            except Exception:  # noqa: BLE001 - a failing destination must not stop the worker
                log.exception("notification for %s failed", inc_id)

    def notify(self, incident_id: str, reason: str, only: str | None = None) -> list[dict[str, Any]]:
        inc = self.incident_row(incident_id)
        recon = self.reconstruction(incident_id)
        return self.notifier.notify(inc, recon, reason, only)

    # ---------------------------------------------------------------- views
    def incident_row(self, incident_id: str) -> dict[str, Any]:
        wf = self.workflow.ensure(incident_id)
        return {"id": incident_id, **{k: wf[k] for k in ("status", "assignee", "containment", "confirmed", "severity_override")}}

    def incident_summary(self, inc: IncidentState) -> dict[str, Any]:
        wf = self.workflow.ensure(inc.id)
        sev = wf.get("severity_override") or inc.severity
        return {
            "id": inc.id, "classification": inc.classification, "score": round(inc.score, 4), "severity": sev,
            "engine_severity": inc.severity, "agents": inc.agents, "events": len(inc.event_ids),
            "first_event_ts": _iso(inc.first_event_ts), "detected_event_ts": _iso(inc.detected_event_ts),
            "detected_wall": _iso(inc.detected_wall), "status": wf["status"], "assignee": wf["assignee"],
            "confirmed": bool(wf["confirmed"]), "chain_status": self._chain_status(inc), "simulated": all(
                self.pipeline.engine.events[e].event.simulated for e in inc.event_ids if e in self.pipeline.engine.events),
        }

    def _chain_status(self, inc: IncidentState) -> str:
        c = next((self.pipeline.engine.cluster_of(e) for e in inc.event_ids if e in self.pipeline.engine.events), None)
        return getattr(c, "chain_status", "unverified_hypothesis")

    def incidents(self) -> list[dict[str, Any]]:
        return sorted((self.incident_summary(i) for i in self.pipeline.incidents.values()),
                      key=lambda x: x["detected_event_ts"], reverse=True)

    def _inc(self, incident_id: str) -> IncidentState:
        inc = self.pipeline.incidents.get(incident_id)
        if inc is None:
            raise KeyError(incident_id)
        return inc

    def reconstruction(self, incident_id: str) -> dict[str, Any]:
        inc = self._inc(incident_id)
        recon = reconstruct(self.pipeline.engine, inc.event_ids, incident_id, self.collector_health())
        wf = self.workflow.ensure(incident_id)
        if wf.get("severity_override"):
            recon["severity_engine"], recon["severity"] = recon["severity"], wf["severity_override"]
        return recon

    def graph(self, incident_id: str) -> dict[str, Any]:
        return build_graph(self.pipeline.engine, self._inc(incident_id).event_ids)

    def analyst(self, incident_id: str) -> dict[str, Any]:
        st = self.settings
        recon = self.reconstruction(incident_id) | {"fleet_agent_ids": [a["agent_id"] for a in self.agents()]}
        return run_analyst(recon, st.analyst_model, st.analyst_url or st.ollama_url, st.analyst_api, st.analyst_api_key,
                           timeout=st.analyst_timeout_s)

    def agents(self) -> list[dict[str, Any]]:
        rows = self.db.all("SELECT agent_id, host_id, COUNT(*) n, MAX(ts) last_ts, SUM(notable) notable, "
                           "MAX(simulated) simulated, MAX(body) body FROM events WHERE category != 'collector' GROUP BY agent_id")
        isolated = set(self.db.get_config("isolated_workloads", []))
        in_incident: dict[str, list[str]] = {}
        for inc in self.pipeline.incidents.values():
            for a in inc.agents:
                in_incident.setdefault(a, []).append(inc.id)
        out = []
        for r in rows:
            b = json.loads(r["body"])
            out.append({"agent_id": r["agent_id"], "host_id": r["host_id"], "sandbox_id": b["sandbox_id"],
                        "workload_id": b["workload_id"], "role": b["metadata"].get("role"),
                        "model": b["metadata"].get("model"), "events": r["n"], "notable_events": r["notable"],
                        "last_seen": _iso(r["last_ts"]), "simulated": bool(r["simulated"]),
                        "source": b["source"], "incidents": sorted(in_incident.get(r["agent_id"], [])),
                        "isolated": b["workload_id"] in isolated})
        return sorted(out, key=lambda a: a["agent_id"])

    def events(self, agent: str | None, category: str | None, min_severity: str | None, notable: bool | None,
               q: str | None, limit: int, before: float | None, before_seq: int | None = None,
               after: float | None = None) -> list[dict[str, Any]]:
        where, args = [], []
        if agent:
            where.append("agent_id=?"); args.append(agent)
        if category:
            where.append("category=?"); args.append(category)
        if min_severity and min_severity in LEVELS:
            where.append("severity IN (%s)" % ",".join("?" * len(LEVELS[LEVELS.index(min_severity):])))
            args += LEVELS[LEVELS.index(min_severity):]
        if notable is not None:
            where.append("notable=?"); args.append(int(notable))
        if q:
            where.append("body LIKE ?"); args.append(f"%{q}%")
        if before is not None and before_seq is not None:
            where.append("(ts < ? OR (ts = ? AND ingest_seq < ?))"); args += [before, before, before_seq]
        elif before is not None:
            where.append("ts < ?"); args.append(before)
        if after is not None:
            where.append("ts >= ?"); args.append(after)
        sql = ("SELECT event_id, ingest_seq FROM events" + (" WHERE " + " AND ".join(where) if where else "")
               + " ORDER BY ts DESC, ingest_seq DESC LIMIT ?")
        rows = self.db.all(sql, (*args, limit))
        ids = [r["event_id"] for r in rows]
        seqs = {r["event_id"]: r["ingest_seq"] for r in rows}
        eng = self.pipeline.engine.events
        return [event_view(eng[i]) | {"incident_id": self.pipeline._event_incident.get(i), "ingest_seq": seqs.get(i),
                                      "ts": eng[i].ts}
                for i in ids if i in eng]

    def overview(self) -> dict[str, Any]:
        incs = self.incidents()
        total = self.db.one("SELECT COUNT(*) n, MIN(ts) t0, MAX(ts) t1, SUM(simulated) sim FROM events") or {}
        conventional = self.db.one("SELECT COUNT(*) n FROM events WHERE severity IN ('high','critical')") or {}
        by_class: dict[str, int] = {}
        for c in self.pipeline.engine.clusters.values():
            by_class[c.classification] = by_class.get(c.classification, 0) + 1
        return {
            "events": total.get("n") or 0, "simulated_events": total.get("sim") or 0,
            "time_range": [_iso(total["t0"]) if total.get("t0") else None, _iso(total["t1"]) if total.get("t1") else None],
            "agents": len(self.agents()), "incidents": incs[:20],
            "open_incidents": sum(1 for i in incs if i["status"] not in CLOSED_STATUSES),
            "conventional_alerts": conventional.get("n") or 0, "ladder": by_class,
            "ingest": self.pipeline.stats, "notifications": self.db.all(
                "SELECT id, incident_id, channel, destination, audience, created_at, status, provider_response "
                "FROM notifications ORDER BY created_at DESC LIMIT 10"),
            "demo": self.demo_state, "analyst_model": self.settings.analyst_model,
            "isolation_adapter": self.workflow.adapter.name,
        }

    # ---------------------------------------------------------------- demo / live separation (v1)
    def store_holds(self, simulated: bool) -> bool:
        """Does the event store hold any simulated (demo) or any live event? Cached; reset clears it."""
        cache = self.__dict__.setdefault("_holds", {})
        if simulated not in cache:
            cache[simulated] = self.db.one("SELECT 1 x FROM events WHERE simulated=? LIMIT 1", (int(simulated),)) is not None
        return cache[simulated]

    def _note_stored(self, simulated: bool) -> None:
        self.__dict__.setdefault("_holds", {})[simulated] = True

    # ---------------------------------------------------------------- demo
    def reset(self, actor: str) -> None:
        """Empty a demo store. Refused if it holds any live event (checked under the write lock, so live ingest
        cannot slip in between the check and the delete). Incident anchors are retired rather than deleted: their
        ids stay reserved (status history is append-only and keeps them), and a re-run demo that reuses event ids
        cannot match an old anchor and inherit an old incident's id and history."""
        with self.db.lock:
            self.__dict__.pop("_holds", None)
            if self.store_holds(simulated=False):
                raise StoreMixError("the store holds live telemetry; only a store without live events can be reset")
            self.db.execute("BEGIN IMMEDIATE")
            try:
                for t in ("events", "raw_ingest", "incidents", "notifications", "isolation_requests"):
                    self.db.execute(f"DELETE FROM {t}")
                self.db.execute("UPDATE incident_anchors SET anchor_event = 'retired:' || incident_id "
                                "WHERE anchor_event NOT LIKE 'retired:%'")
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
            self.db.set_config("isolated_workloads", [])
            self.db.audit(actor, "reset_event_store")
            self.__dict__.pop("_holds", None)
            self.rebuild()
        self.hub.publish({"type": "reset"})

    async def run_demo(self, scenario: str, seed: int, speed: float, actor: str) -> None:
        duration = 1800.0
        t0 = datetime.now(timezone.utc) - timedelta(seconds=duration)
        key = self.settings.collector_keys.get(simulator.SIM_SOURCE)
        run = simulator.build(scenario, seed, duration, key=key, t0=t0)
        self.demo_state = {"running": True, "scenario": scenario, "seed": seed, "speed": speed, "sent": 0,
                           "total": len(run.raw), "description": run.description, "started_by": actor}
        self.db.audit(actor, "demo_started", scenario, {"seed": seed, "speed": speed})
        self.hub.publish({"type": "demo", "demo": self.demo_state})
        prev_ts: float | None = None
        try:
            for raw in run.raw:
                ts = datetime.fromisoformat(raw["timestamp"]).timestamp()
                if prev_ts is not None and ts > prev_ts:
                    await asyncio.sleep(min((ts - prev_ts) / speed, 2.0))
                prev_ts = ts
                try:
                    self.ingest([raw], simulated=True)
                except StoreMixError:  # live telemetry arrived meanwhile: stop rather than mix
                    self.demo_state["stopped"] = "live telemetry arrived; demo stopped"
                    break
                self.demo_state["sent"] += 1
                if self.demo_state["sent"] % 25 == 0:
                    self.hub.publish({"type": "demo", "demo": self.demo_state})
        finally:
            injected = [self.pipeline.engine.events[i] for i in run.malicious_ids if i in self.pipeline.engine.events]
            caught = sorted({self.pipeline._event_incident[i] for i in run.malicious_ids if i in self.pipeline._event_incident})
            self.demo_state = {**self.demo_state, "running": False, "result": {
                "injected_events": len(run.malicious_ids),
                "conventional_alerts_on_injected": sum(1 for s in injected if s.severity >= Severity.HIGH),
                "max_single_event_severity": max((s.severity for s in injected), default=Severity.INFO).label,
                "kausalyx_incidents": caught, "expected": run.expected}}
            self.hub.publish({"type": "demo", "demo": self.demo_state})


class StoreMixError(RuntimeError):
    """Demo and live telemetry would end up in the same event store."""


def _iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None
