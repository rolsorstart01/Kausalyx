"""v1 incident lifecycle: transitions, status history, migration of v0.x statuses."""
import sqlite3

import pytest

from kausalyx.db import MIGRATIONS, Database
from kausalyx.response import NoAdapter, Workflow, WorkflowError


@pytest.fixture()
def wf(tmp_path):
    db = Database(tmp_path / "kx.db")
    db.execute("INSERT INTO users(username, role, pw_hash, created_at) VALUES ('ana','analyst','x',0)")
    return Workflow(db, NoAdapter())


def test_new_incident_starts_as_new_and_history_records_who_and_when(wf):
    assert wf.ensure("KX-1")["status"] == "new"
    wf.set_status("KX-1", "ana", "investigating", "looking at the hand-off")
    wf.set_status("KX-1", "ana", "resolved", "rotated the key")
    wf.set_status("KX-1", "ana", "reopened", "same credential seen again")
    h = wf.history("KX-1")
    assert [(x["from_status"], x["to_status"], x["actor"]) for x in h] == [
        ("new", "investigating", "ana"), ("investigating", "resolved", "ana"), ("resolved", "reopened", "ana")]
    assert all(x["at"] > 0 for x in h) and h[2]["note"] == "same credential seen again"


def test_invalid_transitions_are_refused(wf):
    wf.ensure("KX-2")
    wf.set_status("KX-2", "ana", "resolved")
    with pytest.raises(WorkflowError, match="cannot move"):
        wf.set_status("KX-2", "ana", "investigating")   # must be reopened first


def test_confirmed_only_through_confirm_and_benign_needs_a_reason(wf):
    wf.ensure("KX-3")
    with pytest.raises(WorkflowError, match="admin action"):
        wf.set_status("KX-3", "ana", "confirmed")
    with pytest.raises(WorkflowError, match="reason"):
        wf.set_status("KX-3", "ana", "benign", "fp")
    wf.set_status("KX-3", "ana", "benign", "scheduled audit job, owner confirmed")
    assert wf.ensure("KX-3")["status"] == "benign"
    wf.ensure("KX-4")
    with pytest.raises(WorkflowError):
        wf.confirm("KX-4", "admin", "too short")
    row = wf.confirm("KX-4", "admin", "verified with the platform team: key used from an unknown host")
    assert row["status"] == "confirmed" and row["confirmed"] == 1
    assert wf.history("KX-4")[-1]["to_status"] == "confirmed"


def test_history_is_append_only(wf):
    wf.ensure("KX-5")
    wf.set_status("KX-5", "ana", "investigating")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        wf.db.execute("UPDATE incident_status_history SET actor='someone-else'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        wf.db.execute("DELETE FROM incident_status_history")


def test_v0_statuses_are_mapped_by_the_migration(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL)")
    for f in sorted(MIGRATIONS.glob("*.sql")):
        v = int(f.name.split("_")[0])
        if v < 3:
            con.executescript(f.read_text())
            con.execute("INSERT INTO schema_version VALUES (?, 0)", (v,))
    for i, st in enumerate(["open", "investigating", "contained", "closed"]):
        con.execute("INSERT INTO incidents(id, created_at, updated_at, status, containment) VALUES (?,?,?,?,?)",
                    (f"KX-{i}", 0, 0, st, "wl-1 isolated via simulated adapter" if st == "contained" else None))
    con.commit()
    con.close()
    db = Database(path)
    got = {r["id"]: (r["status"], r["containment"]) for r in db.all("SELECT id, status, containment FROM incidents")}
    assert got == {"KX-0": ("new", None), "KX-1": ("investigating", None),
                   "KX-2": ("investigating", "wl-1 isolated via simulated adapter"), "KX-3": ("resolved", None)}
    hist = db.all("SELECT incident_id, from_status, to_status, actor FROM incident_status_history ORDER BY id")
    assert {(h["incident_id"], h["from_status"], h["to_status"]) for h in hist} == {
        ("KX-0", "open", "new"), ("KX-2", "contained", "investigating"), ("KX-3", "closed", "resolved")}
    assert all(h["actor"] == "migration" for h in hist)
