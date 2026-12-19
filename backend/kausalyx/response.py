"""Human-in-the-loop response workflow.

Nothing here acts on its own. Every state change is made by an authenticated user and written to the
hash-chained audit log. Isolation needs a request by one person and approval by a *different* admin,
and is then executed only through the adapter configured in KX_ISOLATION_ADAPTER:

  none       (default) - isolation is recorded as approved but cannot be executed
  simulated  - marks simulated workloads as isolated inside Kausalyx; refuses any non-simulated workload
  lab        - stops lab agent processes that Kausalyx's own lab runner started (pids it registered);
               refuses anything else

No adapter terminates arbitrary host processes or touches production infrastructure.
"""

from __future__ import annotations

import json
import os
import signal
import time
import uuid
from pathlib import Path
from typing import Any, Protocol

from .db import Database

# v1 lifecycle. "confirmed" is reached only through Workflow.confirm (admin, with a verification note);
# "benign" (benign / false positive) needs a reason. Evidence is never deleted by a status change.
STATUSES = ["new", "investigating", "confirmed", "benign", "resolved", "reopened"]
TRANSITIONS: dict[str, set[str]] = {
    "new": {"investigating", "confirmed", "benign", "resolved"},
    "investigating": {"confirmed", "benign", "resolved"},
    "confirmed": {"resolved"},
    "benign": {"reopened", "resolved"},
    "resolved": {"reopened"},
    "reopened": {"investigating", "confirmed", "benign", "resolved"},
}
CLOSED_STATUSES = {"benign", "resolved"}


class WorkflowError(ValueError):
    pass


class IsolationAdapter(Protocol):
    name: str

    def isolate(self, workload_id: str, simulated: bool) -> tuple[bool, str]: ...


class NoAdapter:
    name = "none"

    def isolate(self, workload_id: str, simulated: bool) -> tuple[bool, str]:
        return False, "no isolation adapter configured (KX_ISOLATION_ADAPTER=none); approval recorded only"


class SimulatedAdapter:
    name = "simulated"

    def __init__(self, db: Database):
        self.db = db

    def isolate(self, workload_id: str, simulated: bool) -> tuple[bool, str]:
        if not simulated:
            return False, "refused: simulated adapter only acts on workloads whose telemetry is simulated"
        iso = set(self.db.get_config("isolated_workloads", []))
        iso.add(workload_id)
        self.db.set_config("isolated_workloads", sorted(iso))
        return True, f"simulated workload {workload_id} marked isolated (no real process was touched)"


class LabAdapter:
    """Stops lab agent subprocesses, and only those registered by kausalyx.lab in the registry file."""

    name = "lab"

    def __init__(self, registry: Path):
        self.registry = registry

    def isolate(self, workload_id: str, simulated: bool) -> tuple[bool, str]:
        if not self.registry.exists():
            return False, "refused: no lab registry (lab not running)"
        reg = json.loads(self.registry.read_text())
        pid = reg.get(workload_id)
        if not pid:
            return False, f"refused: {workload_id} is not a registered lab workload"
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError as exc:
            return False, f"lab process {pid} could not be stopped: {exc}"
        return True, f"lab workload {workload_id} (pid {pid}, started by the Kausalyx lab) stopped"


def make_adapter(name: str, db: Database, data_dir: Path) -> IsolationAdapter:
    if name == "simulated":
        return SimulatedAdapter(db)
    if name == "lab":
        return LabAdapter(data_dir / "lab-registry.json")
    return NoAdapter()


ISOLATION_REQUEST_TTL_S = float(os.getenv("KX_ISOLATION_REQUEST_TTL_S", "3600"))


class Workflow:
    def __init__(self, db: Database, adapter: IsolationAdapter, request_ttl_s: float = ISOLATION_REQUEST_TTL_S):
        self.db, self.adapter, self.request_ttl_s = db, adapter, request_ttl_s

    def ensure(self, incident_id: str) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM incidents WHERE id=?", (incident_id,))
        if row:
            return row
        now = time.time()
        self.db.execute("INSERT OR IGNORE INTO incidents(id, created_at, updated_at, status) VALUES (?,?,?,'new')",
                        (incident_id, now, now))
        return self.db.one("SELECT * FROM incidents WHERE id=?", (incident_id,)) or {}

    def _set(self, incident_id: str, actor: str, action: str, **fields: Any) -> dict[str, Any]:
        self.ensure(incident_id)
        sets = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE incidents SET {sets}, updated_at=? WHERE id=?",
                        (*fields.values(), time.time(), incident_id))
        self.db.audit(actor, action, incident_id, fields)
        return self.ensure(incident_id)

    def _transition(self, incident_id: str, actor: str, to: str, note: str | None, action: str,
                    **fields: Any) -> dict[str, Any]:
        with self.db.lock:
            cur = self.ensure(incident_id)["status"]
            if to != cur and to not in TRANSITIONS.get(cur, set()):
                raise WorkflowError(f"cannot move an incident from {cur} to {to}; allowed: "
                                    f"{', '.join(sorted(TRANSITIONS.get(cur, set()))) or 'none'}")
            row = self._set(incident_id, actor, action, status=to, **fields)
            if to != cur:
                self.db.execute("INSERT INTO incident_status_history(incident_id, from_status, to_status, actor, at, note)"
                                " VALUES (?,?,?,?,?,?)", (incident_id, cur, to, actor, time.time(), (note or "")[:1000]))
            return row

    def set_status(self, incident_id: str, actor: str, status: str, note: str | None = None) -> dict[str, Any]:
        if status not in STATUSES:
            raise WorkflowError(f"status must be one of {STATUSES}")
        if status == "confirmed":
            raise WorkflowError("confirming a security incident is an admin action with a verification note "
                                "(POST /api/incidents/{id}/confirm)")
        if status == "benign" and len((note or "").strip()) < 10:
            raise WorkflowError("marking an incident benign / false positive needs a reason (10+ characters)")
        return self._transition(incident_id, actor, status, note, f"status:{status}")

    def history(self, incident_id: str) -> list[dict[str, Any]]:
        return self.db.all("SELECT from_status, to_status, actor, at, note FROM incident_status_history "
                           "WHERE incident_id=? ORDER BY id", (incident_id,))

    def assign(self, incident_id: str, actor: str, assignee: str) -> dict[str, Any]:
        if not self.db.one("SELECT 1 FROM users WHERE username=?", (assignee,)):
            raise WorkflowError(f"unknown user {assignee}")
        return self._set(incident_id, actor, "assign", assignee=assignee)

    def escalate(self, incident_id: str, actor: str, severity: str, note: str) -> dict[str, Any]:
        return self._set(incident_id, actor, "escalate", severity_override=severity, containment=f"escalated: {note}"[:500])

    def confirm(self, incident_id: str, actor: str, verification_note: str) -> dict[str, Any]:
        if len(verification_note.strip()) < 20:
            raise WorkflowError("confirming a security incident needs a description of the independent verification")
        return self._transition(incident_id, actor, "confirmed", verification_note, "confirm_security_incident",
                                confirmed=1)

    # ----------------------------------------------------------- isolation
    def _expire_stale(self) -> None:
        cutoff = time.time() - self.request_ttl_s
        for r in self.db.all("SELECT id, incident_id FROM isolation_requests WHERE status='pending' AND requested_at < ?",
                             (cutoff,)):
            self.db.execute("UPDATE isolation_requests SET status='expired', result=? WHERE id=? AND status='pending'",
                            (f"not decided within {self.request_ttl_s:.0f}s", r["id"]))
            self.db.audit("system", "isolation_expired", r["incident_id"], {"request": r["id"]})

    def request_isolation(self, incident_id: str, actor: str, workload_id: str, reason: str) -> dict[str, Any]:
        self.ensure(incident_id)
        self._expire_stale()
        if self.db.one("SELECT 1 FROM isolation_requests WHERE workload_id=? AND status='pending'", (workload_id,)):
            raise WorkflowError(f"an isolation request for {workload_id} is already pending")
        rid = f"ISO-{uuid.uuid4().hex[:8]}"
        self.db.execute("INSERT INTO isolation_requests(id, incident_id, workload_id, requested_by, requested_at, reason)"
                        " VALUES (?,?,?,?,?,?)", (rid, incident_id, workload_id, actor, time.time(), reason[:500]))
        self.db.audit(actor, "isolation_requested", incident_id, {"request": rid, "workload": workload_id, "reason": reason})
        return self.db.one("SELECT * FROM isolation_requests WHERE id=?", (rid,)) or {}

    def decide_isolation(self, request_id: str, actor: str, approve: bool, simulated: bool,
                         restated: str | None = None, still_involved: bool = True) -> dict[str, Any]:
        self._expire_stale()
        req = self.db.one("SELECT * FROM isolation_requests WHERE id=?", (request_id,))
        if not req:
            raise WorkflowError("unknown isolation request")
        if req["status"] != "pending":
            raise WorkflowError(f"request already {req['status']}")
        if req["requested_by"] == actor:
            raise WorkflowError("two-person rule: the requester cannot approve or reject their own request")
        if approve and restated != req["workload_id"]:
            raise WorkflowError("to approve, restate the workload id being isolated (workload_id)")
        if approve and not still_involved:
            raise WorkflowError("the workload is no longer part of this incident; reject and request again if needed")
        status, result = "rejected", "rejected by approver"
        if approve:
            ok, result = self.adapter.isolate(req["workload_id"], simulated)
            status = "executed" if ok else ("approved" if isinstance(self.adapter, NoAdapter) else "failed")
        self.db.execute("UPDATE isolation_requests SET status=?, decided_by=?, decided_at=?, result=? WHERE id=?",
                        (status, actor, time.time(), result, request_id))
        self.db.audit(actor, f"isolation_{'approved' if approve else 'rejected'}", req["incident_id"],
                      {"request": request_id, "adapter": self.adapter.name, "status": status, "result": result})
        if status == "executed":
            # containment is recorded on the incident; the lifecycle moves to investigating if it was new
            self._set(req["incident_id"], actor, "containment",
                      containment=f"{req['workload_id']} isolated via {self.adapter.name} adapter")
            if self.ensure(req["incident_id"])["status"] in ("new", "reopened"):
                self._transition(req["incident_id"], actor, "investigating", "isolation executed", "status:investigating")
        return self.db.one("SELECT * FROM isolation_requests WHERE id=?", (request_id,)) or {}
