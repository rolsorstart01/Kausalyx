"""v1 security hardening: append-only audit log, unknown-user timing, isolation request rules."""
import sqlite3
import time

import pytest

from kausalyx import auth
from kausalyx.db import Database
from kausalyx.response import NoAdapter, SimulatedAdapter, Workflow, WorkflowError


@pytest.fixture()
def db(tmp_path):
    return Database(tmp_path / "kx.db")


def test_audit_log_cannot_be_updated_or_deleted(db):
    db.audit("alice", "login")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("UPDATE audit_log SET actor='mallory'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("DELETE FROM audit_log")
    assert db.verify_audit_chain() == (True, None)


def test_unknown_user_costs_the_same_scrypt_work():
    stored = auth.hash_password("correct horse battery")
    t0 = time.perf_counter(); auth.check_password("wrong", stored); known = time.perf_counter() - t0
    auth.burn_password_check("warm-up")
    t0 = time.perf_counter(); auth.burn_password_check("wrong"); unknown = time.perf_counter() - t0
    assert unknown > known * 0.3  # same order of magnitude (both run scrypt), not a precise timing test


def test_isolation_request_rules(db):
    wf = Workflow(db, SimulatedAdapter(db), request_ttl_s=3600)
    req = wf.request_isolation("KX-1", "ana", "wl-1", "contain the relay")
    with pytest.raises(WorkflowError, match="already pending"):
        wf.request_isolation("KX-1", "bob", "wl-1", "again")
    with pytest.raises(WorkflowError, match="restate"):
        wf.decide_isolation(req["id"], "adm", True, True, restated="wl-2")
    with pytest.raises(WorkflowError, match="no longer part"):
        wf.decide_isolation(req["id"], "adm", True, True, restated="wl-1", still_involved=False)
    out = wf.decide_isolation(req["id"], "adm", True, True, restated="wl-1")
    assert out["status"] == "executed"
    assert wf.ensure("KX-1")["status"] == "investigating"   # containment recorded, lifecycle moved on


def test_isolation_requests_expire(db):
    wf = Workflow(db, NoAdapter(), request_ttl_s=0.01)
    req = wf.request_isolation("KX-2", "ana", "wl-9", "contain")
    time.sleep(0.05)
    with pytest.raises(WorkflowError, match="already expired"):
        wf.decide_isolation(req["id"], "adm", True, False, restated="wl-9")
    assert any(r["action"] == "isolation_expired" for r in db.all("SELECT action FROM audit_log"))
    wf.request_isolation("KX-2", "ana", "wl-9", "contain again")  # a new request is allowed after expiry


def test_rejecting_needs_no_restatement_and_kausalyx_never_isolates_on_its_own(db):
    wf = Workflow(db, SimulatedAdapter(db))
    req = wf.request_isolation("KX-3", "ana", "wl-3", "contain")
    assert wf.decide_isolation(req["id"], "adm", False, True)["status"] == "rejected"
    assert db.get_config("isolated_workloads", []) == []
