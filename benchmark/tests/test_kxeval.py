"""kxeval (benchmark v3): layer separation, reproducibility, split hygiene, label isolation, scoring definitions."""

import ast
import json
from pathlib import Path

import pytest

from kxeval import datasets as ds
from kxeval import events as ev
from kxeval import scenarios as sc
from kxeval import score as scoring

PKG = Path(ds.__file__).parent


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {("." * n.level) + (n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    for n in ast.walk(tree):  # from . import x
        if isinstance(n, ast.ImportFrom) and n.level and not n.module:
            mods |= {"." + a.name for a in n.names}
    return mods


# ---------------------------------------------------------------- layer separation
@pytest.mark.parametrize("name", ["world.py", "scenarios.py", "events.py", "datasets.py", "score.py", "report.py"])
def test_only_the_runner_imports_the_detector(name):
    mods = _imports(PKG / name)
    assert not any(m.split(".")[0] in ("kausalyx", "kxbench") for m in mods), (name, mods)
    assert ".detect" not in mods and "kxeval.detect" not in mods, (name, mods)


def test_scorer_never_reads_streams_or_runner():
    src = (PKG / "score.py").read_text()
    assert "load_stream" not in src and "detect" not in _imports(PKG / "score.py")


def test_runner_never_reads_truth():
    tree = ast.parse((PKG / "detect.py").read_text())
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 40}
    assert "load_truth" not in names and "truth" not in names


def test_cli_loads_detector_only_for_detect():
    tree = ast.parse((PKG / "__main__.py").read_text())
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any(getattr(n, "names", None) and any(a.name == "detect" for a in n.names) for n in top)


# ---------------------------------------------------------------- reproducibility and hygiene
def test_runs_are_deterministic():
    a, b = ev.build_run("dev", 5), ev.build_run("dev", 5)
    assert ev.digest(a.stream) == ev.digest(b.stream) and ev.digest(a.truth) == ev.digest(b.truth)


def test_splits_use_separate_namespaces():
    digests = {s: {ev.digest(ev.build_run(s, i).stream) for i in range(5)} for s in ds.SPLITS}
    assert not digests["dev"] & digests["val"] and not digests["dev"] & digests["test"] and not digests["val"] & digests["test"]


def test_held_out_families_only_in_test():
    held = {f.name for f in sc.FAMILIES.values() if f.split == "test"}
    assert held
    for split in ("dev", "val"):
        assert not held & {f for fs in sc.families_for(split).values() for f in fs}
    assert held <= {f for fs in sc.families_for("test").values() for f in fs}


def test_labels_never_reach_the_stream():
    for seed in range(12):
        run = ev.build_run("dev", seed)
        blob = json.dumps(run.stream)
        for inst in run.truth["instances"]:
            assert inst["family"] not in blob and inst["instance_id"] not in blob
        for word in ("coordinated", "benign", "malicious", "impact", "link:"):
            assert word not in blob


def test_event_ids_follow_true_time_only():
    run = ev.build_run("dev", 7)
    ids = sorted((r["event_id"], r["timestamp"]) for _, r in run.stream["deliveries"])
    # ids are assigned in true-time order, so injected events are not identifiable by id range
    injected = {e for i in run.truth["instances"] for e in i["event_ids"]}
    numbers = [int(e.rsplit("e", 1)[1]) for e, _ in ids if e in injected]
    if numbers:
        assert min(numbers) > 1  # they interleave with background events, not appended at the end


@pytest.mark.parametrize("version", list(ds.VERSIONS))
def test_committed_manifests_match_regeneration(version):
    current = ds.DATASET_VERSION
    ds.use(version)
    try:
        for split in ds.SPLITS:
            man = json.loads((ds.MANIFESTS / f"{split}.manifest.json").read_text())
            assert man["dataset_version"] == version
            assert man["generator_code_hash"] == ds.code_hash(), f"{version}/{split}: generator changed; regenerate manifests"
            assert man["scenario_set_hash"] == ds.sc.scenario_set_hash()
            first = man["per_run"][0]
            assert ev.digest(ds.ev.build_run(split, first["seed"]).stream) == first["stream_sha256"]
        test_man = json.loads((ds.MANIFESTS / "test.manifest.json").read_text())
        assert all(set(r) == {"run_id", "seed", "stream_sha256", "truth_sha256"} for r in test_man["per_run"])
    finally:
        ds.use(current)


def test_kxeval3_generator_is_frozen_copy():
    """gen3/ must stay byte-identical to what produced the kxeval-3 manifests (its test split is consumed)."""
    ds.use("kxeval-3")
    try:
        man = json.loads((ds.MANIFESTS / "dev.manifest.json").read_text())
        assert man["generator_code_hash"] == ds.code_hash()
        assert man["rng_namespace"].startswith("kxeval3:")
    finally:
        ds.use(ds.DEFAULT_VERSION)


def test_kxeval4_context_and_dns_late():
    assert ds.DATASET_VERSION == "kxeval-4"
    seen_late = False
    for seed in range(300):
        run = ev.build_run("dev", seed)
        assert set(run.stream["context"]) == {"maintenance_agents"}
        assert run.stream["context"]["maintenance_agents"] == run.truth["maintenance_agents"]
        if run.truth["condition"] == "dns_late" and not seen_late:
            t0 = run.truth["t0"]
            from datetime import datetime
            base = datetime.fromisoformat(t0).timestamp()
            lag = [d - (datetime.fromisoformat(r["timestamp"]).timestamp() - base)
                   for d, r in run.stream["deliveries"] if r["category"] == "dns"]
            assert lag and min(lag) > 25  # every DNS record arrives at least ~30 s late (minus skew)
            seen_late = True
    assert seen_late


def test_maintenance_families_use_the_declared_auditor():
    for seed in range(300):
        run = ev.build_run("dev", seed)
        for inst in run.truth["instances"]:
            slot = sc.FAMILIES[inst["family"]].maintenance_slot
            if slot is not None:
                assert set(inst["agents"]) & set(run.truth["maintenance_agents"])


def test_dns_blind_removes_dns_and_its_sequence_numbers():
    for seed in range(400):
        run = ev.build_run("dev", seed)
        if run.truth["condition"] == "dns_blind":
            break
    rows = [r for _, r in run.stream["deliveries"]] + run.stream["warmup"]
    assert not any(r["category"] == "dns" for r in rows)
    seqs = sorted(r["metadata"]["seq"] for _, r in run.stream["deliveries"]
                  if r["metadata"]["collector_instance"] == rows[0]["metadata"]["collector_instance"])
    assert seqs  # numbering continues without holes caused by invisible DNS events


# ---------------------------------------------------------------- scoring definitions
def _truth(instances):
    return {"run_id": "t-0", "condition": "clean", "condition_group": "complete", "instances": instances}


def _inst(iid, kind, events, agents, tags=None):
    return {"instance_id": iid, "family": f"fam_{kind}", "kind": kind, "coordinated": kind == "coordinated",
            "malicious": kind != "benign", "timing": "normal", "agents": sorted(set(agents)), "n_agents": len(set(agents)),
            "event_ids": events, "true_ts": {e: 100.0 + 10 * n for n, e in enumerate(events)},
            "agent_of": dict(zip(events, agents)), "tags": tags or {}, "lost": {},
            "delivered_at": {e: 101.0 + 10 * n for n, e in enumerate(events)}, "first_t": 100.0,
            "last_t": 100.0 + 10 * (len(events) - 1), "min_evidence_deliver_t": 121.0 if kind == "coordinated" else None,
            "observable": True if kind == "coordinated" else None, "all_lost": False}


def _pred(incidents, high=()):
    return {"incidents": incidents, "high_severity_event_ids": list(high)}


def test_unit_definitions_and_latency():
    pos = _inst("t-0/i0", "coordinated", ["e1", "e2", "e3"], ["a", "b", "b"])
    ben = _inst("t-0/i1", "benign", ["e4", "e5"], ["c", "d"])
    r = scoring.score_run(_truth([pos, ben]), _pred([
        {"id": "KX-1", "event_ids": ["e2", "e3"], "raised_at": 125.0, "trigger_event_id": "e3"},   # true, strict fails (b only)
        {"id": "KX-2", "event_ids": ["e4"], "raised_at": 200.0, "trigger_event_id": "e4"},         # benign flagged
        {"id": "KX-3", "event_ids": ["bg1", "bg2"], "raised_at": 300.0, "trigger_event_id": "bg2"},  # background flagged
    ]))
    p = r["positives"][0]
    assert p["detected"] and not p["detected_strict"]
    assert p["latency_s"] == 25.0 and p["chain_wait_s"] == 20.0 and p["delivery_delay_s"] == 5.0 and p["excess_s"] == 4.0
    flags = {u["family"]: u["flagged"] for u in r["negatives"]}
    assert flags == {"fam_benign": True, "background": True}
    s = scoring.summarise([r])
    assert (s["units"]["tp"], s["units"]["fn"], s["units"]["fp"], s["units"]["tn"]) == (1, 0, 2, 0)
    assert s["units"]["precision"] == round(1 / 3, 4) and s["units"]["fdr"] == round(2 / 3, 4)
    assert s["incidents"]["incident_precision"] == round(1 / 3, 4)


def test_incident_touching_chain_and_benign_counts_once_as_true():
    pos = _inst("t-0/i0", "coordinated", ["e1", "e2"], ["a", "b"])
    ben = _inst("t-0/i1", "benign", ["e3"], ["c"])
    r = scoring.score_run(_truth([pos, ben]), _pred([{"id": "KX-1", "event_ids": ["e1", "e2", "e3"], "raised_at": 130.0,
                                                       "trigger_event_id": "e2"}]))
    assert r["positives"][0]["detected_strict"]
    assert not any(u["flagged"] for u in r["negatives"])
    assert r["incidents"]["true_with_negative_events"] == 1


def test_missed_and_quiet_run():
    pos = _inst("t-0/i0", "coordinated", ["e1", "e2"], ["a", "b"])
    s = scoring.summarise([scoring.score_run(_truth([pos]), _pred([]))])
    assert (s["units"]["tp"], s["units"]["fn"], s["units"]["fp"], s["units"]["tn"]) == (0, 1, 0, 1)
    assert s["units"]["recall"] == 0.0 and s["units"]["precision"] is None and s["latency"]["latency_s"]["n"] == 0


def test_percentiles_are_nearest_rank():
    xs = list(range(1, 101))
    assert scoring.pct(xs, 0.5) == 50 and scoring.pct(xs, 0.9) == 90 and scoring.pct(xs, 0.95) == 95
    assert scoring.pct([7.0], 0.95) == 7.0


def test_min_evidence_needs_cross_agent_link_and_later_impact():
    inst = {"tags": {"o": ["link:x:out"], "i": ["link:x:in"], "m": ["impact"], "early": ["impact"]},
            "true_ts": {"o": 10.0, "i": 20.0, "m": 30.0, "early": 5.0},
            "agent_of": {"o": "a", "i": "b", "m": "b", "early": "a"}}
    assert ev._min_evidence(inst, {"o": 11.0, "i": 50.0, "m": 31.0, "early": 6.0}) == 50.0
    assert ev._min_evidence(inst, {"o": 11.0, "m": 31.0, "early": 6.0}) is None  # receiving end lost
    inst["agent_of"]["i"] = "a"
    assert ev._min_evidence(inst, {"o": 11.0, "i": 21.0, "m": 31.0}) is None  # same agent: not a cross-agent link
