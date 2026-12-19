"""Detector runner for kxeval: the ONLY kxeval module that imports the detector.

It reads stream files (never truth files), replays each run through the same normaliser and
pipeline the ingest API uses, and writes predictions: the incidents the detector raised, when
(delivery-time clock) and on which delivered event, plus a per-stage processing profile.

It does not score. Scoring is kxeval/score.py, which never imports the detector or this module.

Per run, the detector trains its behavioural baseline on that run's attack-free warm-up only
(what a deployment does with its own fleet) and keeps the shipped engine configuration and the
shipped anomaly threshold. No label reaches it.

Detector selection: --detector current (backend/kausalyx, default) or frozen (benchmark/frozen/kausalyx).
"""

from __future__ import annotations

import hashlib
import importlib
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import datasets as ds

ROOT = Path(__file__).resolve().parents[2]
DETECTOR_DIRS = {"current": ROOT / "backend", "frozen": ROOT / "benchmark" / "frozen"}
META_PREFIXES = ("gap-", "silent-")  # detector-generated telemetry-health events (random ids); not scenario events


def register_detector_dir(path: Path, name: str = "custom") -> str:
    """Evaluate a detector build from any directory that contains kausalyx/ (e.g. an older git checkout)."""
    DETECTOR_DIRS[name] = Path(path).resolve()
    return name


def detector_hash(which: str) -> str:
    h = hashlib.sha256()
    for p in sorted((DETECTOR_DIRS[which] / "kausalyx").glob("*.py")):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


class Detector:
    """Thin adapter around one detector build."""

    def __init__(self, which: str = "current", engine_overrides: dict[str, Any] | None = None):
        sys.path.insert(0, str(DETECTOR_DIRS[which]))
        for m in [m for m in sys.modules if m == "kausalyx" or m.startswith("kausalyx.")]:
            del sys.modules[m]
        self.which = which
        self.anomaly = importlib.import_module("kausalyx.anomaly")
        self.correlation = importlib.import_module("kausalyx.correlation")
        self.pipeline = importlib.import_module("kausalyx.pipeline")
        self.policy = importlib.import_module("kausalyx.policy")
        self.schema = importlib.import_module("kausalyx.schema")
        self.training = importlib.import_module("kausalyx.training")
        self.shipped = self.training.load_or_train()
        self.engine_overrides = engine_overrides or {}
        self.engine_config = self.correlation.EngineConfig(**self.engine_overrides)

    def fleet_baseline(self, warmup: list[dict[str, Any]]) -> Any:
        events = self.training.to_events(warmup)
        cut = int(len(events) * 0.7)
        b = self.anomaly.Baseline().fit(events[:cut]).calibrate(events[cut:])
        b.threshold = self.shipped.threshold  # the shipped, validated threshold; the model is fitted per fleet
        return b

    def run(self, stream: dict[str, Any], profile: bool = True) -> dict[str, Any]:
        pipe = self.pipeline.Pipeline(
            self.fleet_baseline(stream["warmup"]), self.correlation.EngineConfig(**self.engine_overrides),
            {p["sandbox_id"]: self.policy.SandboxPolicy.from_dict(p) for p in stream["policies"]}, allow_replay=True)
        if profile and hasattr(pipe, "timings"):
            pipe.timings = {}
        HIGH = self.schema.Severity.HIGH
        raised: dict[str, dict[str, Any]] = {}
        high: list[str] = []
        per_event: list[float] = []
        statuses: dict[str, int] = {}
        t_run = time.perf_counter()
        for deliver_t, raw in stream["deliveries"]:
            t0 = time.perf_counter()
            res = pipe.ingest_raw(raw, simulated=True)
            per_event.append(time.perf_counter() - t0)
            statuses[res.status] = statuses.get(res.status, 0) + 1
            for se in res.scored:
                if se.severity >= HIGH and not se.event.event_id.startswith(META_PREFIXES):
                    high.append(se.event.event_id)
            for iid in res.incidents_created:
                raised.setdefault(iid, {"raised_at": deliver_t, "trigger_event_id": raw.get("event_id")})
        wall = time.perf_counter() - t_run
        incidents = []
        for inc in pipe.incidents.values():
            c = pipe.incident_cluster(inc.id)
            first = raised.get(inc.id) or {}
            incidents.append({
                "id": inc.id,
                "event_ids": sorted(e for e in inc.event_ids if not e.startswith(META_PREFIXES)),
                "agents": sorted(inc.agents), "classification": inc.classification, "severity": inc.severity,
                "score": inc.score, "chain_status": getattr(c, "chain_status", None) if c else None,
                "raised_at": first.get("raised_at"), "trigger_event_id": first.get("trigger_event_id"),
            })
        timing = {"wall_s": round(wall, 4), "events": len(per_event),
                  "ingest_ms_p50": round(1000 * statistics.median(per_event), 4) if per_event else None,
                  "ingest_ms_p99": round(1000 * sorted(per_event)[int(0.99 * (len(per_event) - 1))], 4) if per_event else None,
                  "ingest_ms_max": round(1000 * max(per_event), 4) if per_event else None,
                  "stages_s": {k: round(v, 5) for k, v in sorted((getattr(pipe, "timings", None) or {}).items())}}
        return {"run_id": stream["run_id"], "incidents": sorted(incidents, key=lambda i: i["id"]),
                "high_severity_event_ids": sorted(set(high)), "ingest_status": statuses, "timing": timing}


LEDGER = ds.BENCH / "results" / "kxeval-ledger.jsonl"


def guard_test(det_hash: str, final: bool, rerun_reason: str | None, split_digest: str | None = None) -> None:
    if not final:
        raise SystemExit("refusing to run the held-out test split without --final (protocol: docs/benchmark-v3.md)")
    if LEDGER.exists():
        prior = [json.loads(x) for x in LEDGER.read_text().splitlines() if x.strip()]
        if any(p.get("split") == "test" and p.get("detector_hash") == det_hash
               and (split_digest is None or p.get("dataset_split_digest") == split_digest)
               for p in prior) and not rerun_reason:
            raise SystemExit("test split already run for this detector hash; pass --rerun-reason to record a re-run")


def run_split(split: str, which: str = "current", out: Path | None = None, limit: int | None = None,
              engine_overrides: dict[str, Any] | None = None, note: str = "", final: bool = False,
              rerun_reason: str | None = None, quiet: bool = False) -> Path:
    det_hash = detector_hash(which)
    man_path = ds.DATA / split / "manifest.json"
    if not man_path.exists():
        raise SystemExit(f"no dataset on disk for {split}; run: python -m kxeval generate {split}")
    man = json.loads(man_path.read_text())
    if split == "test":
        committed = json.loads((ds.MANIFESTS / "test.manifest.json").read_text())
        if committed["split_digest"] != man["split_digest"]:
            raise SystemExit("test data on disk does not match the committed (frozen) test manifest")
        guard_test(det_hash, final, rerun_reason, man["split_digest"])
    det = Detector(which, engine_overrides)
    runs = {}
    ids = ds.run_ids(split)[:limit] if limit else ds.run_ids(split)
    for rid in ids:
        runs[rid] = det.run(ds.load_stream(split, rid))
        if not quiet:
            print(f"{rid} incidents={len(runs[rid]['incidents'])}", file=sys.stderr)
    tag = "-".join(f"{k}={v}" for k, v in sorted((engine_overrides or {}).items()))
    prefix = "kxeval" if ds.DATASET_VERSION == "kxeval-3" else ds.DATASET_VERSION.replace("-", "")
    out = out or ds.BENCH / "results" / f"{prefix}-{split}-{which}-{det_hash}{('-' + tag) if tag else ''}.predictions.json"
    payload = {"format": "kxeval-predictions/1", "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "split": split, "detector": which, "detector_hash": det_hash, "engine_config": det.engine_config.__dict__,
               "engine_overrides": engine_overrides or {}, "anomaly_threshold": det.shipped.threshold,
               "dataset": {k: man[k] for k in ("dataset_version", "generator_version", "scenario_set_hash",
                                               "generator_code_hash", "split_digest")},
               "limit": limit, "note": note, "runs": runs}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1))
    if split == "test":
        with LEDGER.open("a") as f:
            f.write(json.dumps({"at": payload["created_at"], "dataset": ds.DATASET_VERSION, "split": split, "detector": which, "detector_hash": det_hash,
                                "dataset_split_digest": man["split_digest"], "file": out.name, "note": note,
                                "rerun_reason": rerun_reason}) + "\n")
    return out
