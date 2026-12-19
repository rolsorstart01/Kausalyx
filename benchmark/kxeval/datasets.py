"""Versioned datasets for kxeval: split definitions, materialisation, manifests and verification.

INDEPENDENCE RULE: standard library only; never imports `kausalyx`.

Layout (data is generated locally and git-ignored; manifests are committed):

  benchmark/datasets/<version>/<split>.manifest.json     committed: versions, hashes, seeds, per-run digests
  benchmark/data/<version>/<split>/streams/<run>.json.gz  detector input only (no labels)
  benchmark/data/<version>/<split>/truth/<run>.json       scorer input only

Dataset versions: kxeval-4 (default, v1 release; generator in kxeval/) and kxeval-3 (v0.2; frozen
generator copy in kxeval/gen3/, kept reproducible; its test split is consumed). Select with
`python -m kxeval --dataset kxeval-3 ...` or the KXEVAL_DATASET environment variable.

Leakage controls (see docs/benchmark-v3.md):
  * each split draws from its own RNG namespace ("kxeval4:<split>:<seed>"), so no run can repeat
    across splits; verify() also checks that no stream digest appears in two splits;
  * held-out-only families exist only in "test";
  * the test manifest lists no per-run family or condition, only digests and aggregate counts;
  * the runner refuses to run "test" without --final and records every test run in a ledger.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator

from . import events as ev
from . import scenarios as sc
from .gen3 import events as ev3
from .gen3 import scenarios as sc3

# version -> (events module, scenarios module, directory whose world/scenarios/events files are hashed)
VERSIONS: dict[str, tuple[ModuleType, ModuleType, Path]] = {
    "kxeval-4": (ev, sc, Path(__file__).parent),
    "kxeval-3": (ev3, sc3, Path(__file__).parent / "gen3"),
}
DEFAULT_VERSION = "kxeval-4"
BENCH = Path(__file__).resolve().parents[1]
DATASET_VERSION = ""
MANIFESTS = DATA = BENCH  # set by use()
_GEN_DIR = Path(__file__).parent


def use(version: str) -> None:
    """Select the dataset version for every function in this module (and for the runner and CLI)."""
    global DATASET_VERSION, MANIFESTS, DATA, ev, sc, _GEN_DIR
    if version not in VERSIONS:
        raise SystemExit(f"unknown dataset version {version!r}; known: {', '.join(VERSIONS)}")
    ev, sc, _GEN_DIR = VERSIONS[version]
    DATASET_VERSION = version
    MANIFESTS = BENCH / "datasets" / version
    DATA = BENCH / "data" / version


use(os.environ.get("KXEVAL_DATASET", DEFAULT_VERSION))

SPLITS: dict[str, dict[str, Any]] = {
    "dev": {"runs": 200, "use": "development and debugging; may be run, inspected and triaged any number of times"},
    "val": {"runs": 200, "use": "threshold and configuration selection; aggregate metrics only, no per-run triage"},
    "test": {"runs": 400, "use": "final held-out evaluation; run once per frozen detector, never used for tuning"},
}


def code_hash() -> str:
    h = hashlib.sha256()
    for name in ("world.py", "scenarios.py", "events.py"):
        h.update((_GEN_DIR / name).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


# Runs per split by dataset version (kxeval-4 is larger: it has more families and conditions).
RUNS = {"kxeval-3": {"dev": 200, "val": 200, "test": 400}, "kxeval-4": {"dev": 300, "val": 300, "test": 600}}


def seeds(split: str) -> range:
    return range(RUNS[DATASET_VERSION][split])


def iter_runs(split: str, limit: int | None = None) -> Iterator[ev.Run]:
    for i in seeds(split):
        if limit is not None and i >= limit:
            return
        yield ev.build_run(split, i)


def _write_gz(path: Path, obj: Any) -> None:
    # mtime=0 so the same content always produces the same bytes
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(ev.canonical(obj))


def manifest_for(split: str, runs: list[ev.Run]) -> dict[str, Any]:
    fam = Counter(i["family"] for r in runs for i in r.truth["instances"])
    kinds = Counter(i["kind"] for r in runs for i in r.truth["instances"])
    cond = Counter(r.truth["condition"] for r in runs)
    per_run = []
    for r in runs:
        row = {"run_id": r.run_id, "seed": r.truth["seed"], "stream_sha256": ev.digest(r.stream),
               "truth_sha256": ev.digest(r.truth)}
        if split != "test":  # the held-out manifest does not say which run holds what
            row |= {"condition": r.truth["condition"], "families": [i["family"] for i in r.truth["instances"]]}
        per_run.append(row)
    return {
        "dataset_version": DATASET_VERSION, "split": split, "use": SPLITS[split]["use"],
        "generator_version": ev.GENERATOR_VERSION, "scenario_set_version": sc.SCENARIO_SET_VERSION,
        "scenario_set_hash": sc.scenario_set_hash(), "generator_code_hash": code_hash(),
        "rng_namespace": f"{ev.RNG_PREFIX if hasattr(ev, 'RNG_PREFIX') else 'kxeval3'}:{split}:<seed>", "seeds": [min(seeds(split)), max(seeds(split))],
        "runs": len(runs), "instances_by_kind": dict(sorted(kinds.items())),
        "instances_by_family": dict(sorted(fam.items())), "runs_by_condition": dict(sorted(cond.items())),
        "families_in_split": sc.families_for(split), "conditions": ev.CONDITIONS,
        "split_digest": hashlib.sha256("".join(p["stream_sha256"] + p["truth_sha256"] for p in per_run).encode()).hexdigest(),
        "per_run": per_run,
    }


def generate(split: str, limit: int | None = None, out: Path | None = None, write_manifest: bool = True) -> dict[str, Any]:
    base = (out or DATA) / split
    (base / "streams").mkdir(parents=True, exist_ok=True)
    (base / "truth").mkdir(parents=True, exist_ok=True)
    runs = []
    for r in iter_runs(split, limit):
        _write_gz(base / "streams" / f"{r.run_id}.json.gz", r.stream)
        (base / "truth" / f"{r.run_id}.json").write_bytes(ev.canonical(r.truth))
        runs.append(r)
    man = manifest_for(split, runs)
    (base / "manifest.json").write_text(json.dumps(man, indent=1))
    if write_manifest and limit is None:
        MANIFESTS.mkdir(parents=True, exist_ok=True)
        (MANIFESTS / f"{split}.manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    return man


def verify(split: str, data: Path | None = None) -> list[str]:
    """Compare the committed manifest with (a) a fresh regeneration and (b) the files on disk, if present."""
    problems: list[str] = []
    committed = json.loads((MANIFESTS / f"{split}.manifest.json").read_text())
    fresh = manifest_for(split, list(iter_runs(split)))
    for k in ("generator_version", "scenario_set_version", "scenario_set_hash", "generator_code_hash", "split_digest"):
        if committed.get(k) != fresh.get(k):
            problems.append(f"{split}: {k} differs: committed {committed.get(k)} vs regenerated {fresh.get(k)}")
    base = (data or DATA) / split
    if (base / "streams").exists():
        want = {p["run_id"]: p for p in committed["per_run"]}
        for rid, p in want.items():
            sf, tf = base / "streams" / f"{rid}.json.gz", base / "truth" / f"{rid}.json"
            if not sf.exists() or not tf.exists():
                problems.append(f"{split}: {rid} missing on disk")
                continue
            if hashlib.sha256(gzip.decompress(sf.read_bytes())).hexdigest() != p["stream_sha256"]:
                problems.append(f"{split}: {rid} stream on disk differs from manifest")
            if hashlib.sha256(tf.read_bytes()).hexdigest() != p["truth_sha256"]:
                problems.append(f"{split}: {rid} truth on disk differs from manifest")
    return problems


def cross_split_overlap() -> list[str]:
    seen: dict[str, str] = {}
    out = []
    for split in SPLITS:
        p = MANIFESTS / f"{split}.manifest.json"
        if not p.exists():
            continue
        for row in json.loads(p.read_text())["per_run"]:
            other = seen.setdefault(row["stream_sha256"], row["run_id"])
            if other != row["run_id"]:
                out.append(f"stream of {row['run_id']} identical to {other}")
    return out


def load_stream(split: str, run_id: str, data: Path | None = None) -> dict[str, Any]:
    return json.loads(gzip.decompress(((data or DATA) / split / "streams" / f"{run_id}.json.gz").read_bytes()))


def load_truth(split: str, run_id: str, data: Path | None = None) -> dict[str, Any]:
    return json.loads(((data or DATA) / split / "truth" / f"{run_id}.json").read_bytes())


def run_ids(split: str, data: Path | None = None) -> list[str]:
    return sorted(p.name[:-len(".json.gz")] for p in ((data or DATA) / split / "streams").glob("*.json.gz"))
