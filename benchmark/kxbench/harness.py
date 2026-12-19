"""Benchmark harness: the only module that sees both the generator and the detector.

For each run it
  1. trains the detector's behavioural baseline on that run's attack-free warmup traffic only
     (what a deployment does with its own fleet; no labels are passed),
  2. loads the run's sandbox policies (public config format),
  3. feeds the eval events in *delivery* order through the same normaliser/pipeline the ingest API uses,
  4. compares the detector's incidents with the ground truth, which the detector never sees.

The detector configuration is the shipped default; nothing is tuned on benchmark labels.

Usage:
  python -m kxbench.harness dev                 # development split (may be run any number of times)
  python -m kxbench.harness heldout             # held-out split; every run is recorded in results/ledger.jsonl
  python -m kxbench.harness dev2                # generator-2.0 development split (fresh seeds)
  python -m kxbench.harness final2              # generator-2.0 final split: run once, on a frozen detector

Set KX_BENCH_DETECTOR=frozen to evaluate the preserved original detector (benchmark/frozen/kausalyx)
instead of backend/kausalyx, so both detectors can be compared on the same fresh data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DETECTOR = os.getenv("KX_BENCH_DETECTOR", "current")
DETECTOR_DIR = ROOT / "benchmark" / "frozen" if DETECTOR == "frozen" else ROOT / "backend"
sys.path.insert(0, str(DETECTOR_DIR))

from kausalyx.anomaly import Baseline  # noqa: E402
from kausalyx.correlation import EngineConfig  # noqa: E402
from kausalyx.pipeline import Pipeline  # noqa: E402
from kausalyx.policy import SandboxPolicy  # noqa: E402
from kausalyx.schema import Severity  # noqa: E402
from kausalyx.training import load_or_train, to_events  # noqa: E402

from . import generator as gen  # noqa: E402

RESULTS = Path(__file__).resolve().parents[1] / "results"
SHIPPED = load_or_train()  # only its validated anomaly threshold is reused; the model is retrained per fleet


def detector_hash() -> str:
    h = hashlib.sha256()
    for p in sorted((DETECTOR_DIR / "kausalyx").glob("*.py")):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))  # same hash whatever git's line endings
    return h.hexdigest()[:16]


def generator_hash() -> str:
    return hashlib.sha256(Path(gen.__file__).read_bytes()).hexdigest()[:16]


def fleet_baseline(warmup: list[dict[str, Any]]) -> Baseline:
    events = to_events(warmup)
    cut = int(len(events) * 0.7)
    b = Baseline().fit(events[:cut]).calibrate(events[cut:])
    b.threshold = SHIPPED.threshold
    return b


def evaluate_run(run: gen.Run) -> dict[str, Any]:
    t = run.truth
    pipe = Pipeline(fleet_baseline(run.warmup), EngineConfig(),
                    {p["sandbox_id"]: SandboxPolicy.from_dict(p) for p in run.policies}, allow_replay=True)
    attack = set(t["attack_event_ids"])
    first_seen: dict[str, float] = {}       # incident id -> delivery time it was first raised
    trigger_ts: dict[str, float] = {}       # incident id -> event time of the event that raised it
    first_signal: float | None = None       # first delivery time an attack event sits in a cross-agent chain
    baseline_alert_attack = baseline_alert_other = 0
    first_baseline_hit: float | None = None
    t_start = time.perf_counter()
    per_event: list[float] = []
    for deliver_t, raw in run.events:
        t_ev = time.perf_counter()
        res = pipe.ingest_raw(raw, simulated=True)
        per_event.append(time.perf_counter() - t_ev)
        for se in res.scored:
            if se.severity >= Severity.HIGH:
                if se.event.event_id in attack:
                    baseline_alert_attack += 1
                    first_baseline_hit = first_baseline_hit or deliver_t
                else:
                    baseline_alert_other += 1
        if first_signal is None:
            for se in res.scored:
                c = pipe.engine.cluster_of(se.event.event_id) if se.event.event_id in attack else None
                if c is not None and len(c.agents) >= 2 and c.classification != "isolated_anomaly":
                    first_signal = deliver_t
                    break
        for iid in res.incidents_created:
            first_seen.setdefault(iid, deliver_t)
            real = [x.event.ts for x in res.scored if x.event.category.value != "collector"]
            if real:
                trigger_ts.setdefault(iid, real[0])
    elapsed = time.perf_counter() - t_start

    incidents = []
    for inc in pipe.incidents.values():
        c = pipe.incident_cluster(inc.id)
        overlap = inc.event_ids & attack
        edges = list(c.edges.values()) if c else []
        attack_edges = [e for e in edges if e.a in attack and e.b in attack]
        incidents.append({
            "id": inc.id, "classification": inc.classification, "severity": inc.severity, "score": inc.score,
            "n_events": len(inc.event_ids), "agents": inc.agents, "attack_events": len(overlap),
            "edges": len(edges), "attack_edges": len(attack_edges),
            "inferred_edges": sum(1 for e in edges if e.basis == "inferred"),
            "earliest_event": min(inc.event_ids, key=lambda i: pipe.engine.events[i].event.ts),
            "raised_at": first_seen.get(inc.id),
            "trigger_ts": trigger_ts.get(inc.id),
        })
    matched = [i for i in incidents if i["attack_events"] > 0]
    delivered_attack = attack - set(t["attack_dropped"])
    rec: dict[str, Any] = {k: t[k] for k in ("run_id", "family", "kind", "coordinated", "condition", "n_hosts",
                                             "n_events", "n_delivered")}
    rec |= {"n_agents": len(t["agents"]), "incidents": incidents, "n_incidents": len(incidents),
            "detected": bool(matched) if t["coordinated"] else None,
            "false_incidents": len(incidents) - len(matched) if t["kind"] in ("coordinated", "single") else len(incidents),
            "baseline_alerts_attack": baseline_alert_attack, "baseline_alerts_other": baseline_alert_other,
            "seconds": round(elapsed, 3),
            "ingest_ms_p50": round(1000 * statistics.median(per_event), 3) if per_event else None,
            "ingest_ms_max": round(1000 * max(per_event), 3) if per_event else None,
            "attack_dropped": len(t["attack_dropped"])}
    if t["coordinated"]:
        rec["attack_events_delivered"] = len(delivered_attack)
        rec["attack_agents"] = t["attack_agents"]
        rec["baseline_detected"] = baseline_alert_attack > 0
    if matched:
        best = max(matched, key=lambda i: i["attack_events"])
        incident_events = next(inc.event_ids for inc in pipe.incidents.values() if inc.id == best["id"])
        earliest_true = min(delivered_attack, key=lambda i: t["true_ts"][i]) if delivered_attack else None
        # Latency split: event-time from the first attack event to the event that raised the incident
        # (waiting for the chain to unfold), and the rest (delivery delay of that event). Both use
        # observed timestamps, so per-host clock skew (bounded by the generator) blurs the split slightly.
        first_obs = pipe.engine.events[earliest_true].event.ts if earliest_true in pipe.engine.events else None
        structural = (round(best["trigger_ts"] - first_obs, 1)
                      if first_obs is not None and best["trigger_ts"] is not None else None)
        rec["match"] = {
            "latency_s": round(best["raised_at"] - t["first_attack_t"], 1) if best["raised_at"] is not None else None,
            "latency_chain_s": structural,
            "first_signal_s": round(first_signal - t["first_attack_t"], 1) if first_signal is not None else None,
            "attack_span_s": round(t["last_attack_t"] - t["first_attack_t"], 1),
            "event_recall": round(best["attack_events"] / max(1, len(delivered_attack)), 3),
            "event_precision": round(best["attack_events"] / best["n_events"], 3),
            "agent_recall": round(len(set(best["agents"]) & set(t["attack_agents"])) / max(1, len(t["attack_agents"])), 3),
            "edge_precision": round(best["attack_edges"] / best["edges"], 3) if best["edges"] else None,
            "first_event_found": earliest_true in incident_events and best["earliest_event"] == earliest_true,
        }
    return rec


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def _med(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 1) if xs else None


def _pct(xs: list[float], q: float) -> float | None:
    """Nearest-rank percentile."""
    if not xs:
        return None
    ys = sorted(xs)
    return round(ys[max(0, math.ceil(q * len(ys)) - 1)], 1)


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


def _f1(tp: int, fp: int, fn: int) -> float | None:
    return round(2 * tp / (2 * tp + fp + fn), 3) if tp + fp + fn else None


def summarise(records: list[dict[str, Any]]) -> dict[str, Any]:
    pos = [r for r in records if r["coordinated"]]
    neg = [r for r in records if not r["coordinated"]]
    tp = sum(1 for r in pos if r["detected"])
    fp = sum(1 for r in neg if r["n_incidents"] > 0)
    b_tp = sum(1 for r in pos if r["baseline_detected"])
    b_fp = sum(1 for r in neg if r["baseline_alerts_other"] + r["baseline_alerts_attack"] > 0)
    matches = [r["match"] for r in pos if r.get("match")]

    def block(rs: list[dict[str, Any]]) -> dict[str, Any]:
        p = [r for r in rs if r["coordinated"]]
        n = [r for r in rs if not r["coordinated"]]
        m = [r["match"] for r in p if r.get("match")]
        return {"runs": len(rs), "positives": len(p), "detected": sum(1 for r in p if r["detected"]),
                "recall": _rate(sum(1 for r in p if r["detected"]), len(p)),
                "negatives": len(n), "false_positive_runs": sum(1 for r in n if r["n_incidents"] > 0),
                "fpr": _rate(sum(1 for r in n if r["n_incidents"] > 0), len(n)),
                "median_latency_s": _med([x["latency_s"] for x in m if x["latency_s"] is not None]),
                "p90_latency_s": _pct([x["latency_s"] for x in m if x["latency_s"] is not None], 0.90),
                "median_agent_recall": _med([x["agent_recall"] for x in m]),
                "median_event_recall": _med([x["event_recall"] for x in m]),
                "baseline_recall": _rate(sum(1 for r in p if r["baseline_detected"]), len(p)),
                "baseline_fpr": _rate(sum(1 for r in n if r["baseline_alerts_other"] + r["baseline_alerts_attack"] > 0), len(n))}

    by = lambda key: {k: block([r for r in records if r[key] == k]) for k in sorted({r[key] for r in records})}  # noqa: E731
    all_incidents = sum(r["n_incidents"] for r in records)
    true_incidents = sum(1 for r in pos for i in r["incidents"] if i["attack_events"] > 0)
    lat = [m["latency_s"] for m in matches if m["latency_s"] is not None]
    return {
        "definitions": {
            "positive_run": "coordinated family (two or more agents in one chain)",
            "negative_run": "normal, benign look-alike, or single-agent misbehaviour",
            "tp": "positive run where at least one incident contains at least one attack event",
            "fp": "negative run with any incident", "recall": "tp / positive runs", "fpr": "fp / negative runs",
            "precision": "tp / (tp + fp), run level", "f1": "2tp / (2tp + fp + fn)",
            "latency_s": "delivery time the matching incident was first raised minus true time of the first attack event "
                         "(over detected runs)",
            "latency_event_time_s": "observed timestamp of the event that raised the incident minus observed timestamp "
                                    "of the first delivered attack event: the part of latency spent waiting for the "
                                    "chain itself to happen (per-host skew of up to 20 s blurs it)",
            "first_signal_s": "delivery time an attack event first sat in a cross-agent cluster at related-activity "
                              "level or above, minus true time of the first attack event (earliest analyst-visible lead)", "ci": "Wilson 95% interval"},
        "kausalyx": {"tp": tp, "fn": len(pos) - tp, "fp": fp, "tn": len(neg) - fp, "recall": _rate(tp, len(pos)),
                     "recall_ci": wilson(tp, len(pos)), "fpr_ci": wilson(fp, len(neg)), "f1": _f1(tp, fp, len(pos) - tp),
                     "p90_latency_s": _pct(lat, 0.90), "p95_latency_s": _pct(lat, 0.95),
                     "ingest_ms_p50": _med([r["ingest_ms_p50"] for r in records if r.get("ingest_ms_p50") is not None]),
                     "precision": _rate(tp, tp + fp), "fpr": _rate(fp, len(neg)),
                     "incident_precision": _rate(true_incidents, all_incidents),
                     "median_latency_s": _med([m["latency_s"] for m in matches if m["latency_s"] is not None]),
                     "median_attack_span_s": _med([m["attack_span_s"] for m in matches]),
                     "median_latency_event_time_s": _med([m["latency_chain_s"] for m in matches
                                                          if m.get("latency_chain_s") is not None]),
                     "median_first_signal_s": _med([m["first_signal_s"] for m in matches
                                                    if m.get("first_signal_s") is not None]),
                     "median_event_recall": _med([m["event_recall"] for m in matches]),
                     "median_event_precision": _med([m["event_precision"] for m in matches]),
                     "median_agent_recall": _med([m["agent_recall"] for m in matches]),
                     "median_edge_precision": _med([m["edge_precision"] for m in matches if m["edge_precision"] is not None]),
                     "first_event_found_rate": _rate(sum(1 for m in matches if m["first_event_found"]), len(matches))},
        "single_event_baseline": {"tp": b_tp, "fn": len(pos) - b_tp, "fp": b_fp, "tn": len(neg) - b_fp,
                                  "recall": _rate(b_tp, len(pos)), "precision": _rate(b_tp, b_tp + b_fp),
                                  "f1": _f1(b_tp, b_fp, len(pos) - b_tp),
                                  "fpr": _rate(b_fp, len(neg))},
        "by_family": by("family"), "by_kind": by("kind"), "by_condition": by("condition"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("split", choices=list(gen.SPLIT_SEEDS))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--note", default="", help="free-text reason, stored in the ledger")
    args = ap.parse_args()
    det, gh = detector_hash(), generator_hash()
    ledger = RESULTS / "ledger.jsonl"
    RESULTS.mkdir(exist_ok=True)
    if args.split in ("heldout", "final2") and ledger.exists():
        prior = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
        prior = [p for p in prior if p["split"] == args.split and p.get("detector_hash") == det]
        if prior:
            print(f"NOTE: held-out has been run {len(prior)} time(s) before; this run is recorded too.", file=sys.stderr)
    records = []
    for run in gen.iter_runs(args.split, args.limit):
        records.append(evaluate_run(run) | {"stream_sha256": run.digest()})
        print(f"{run.run_id:>15} {run.family:<22} {run.condition:<20} incidents={records[-1]['n_incidents']} "
              f"detected={records[-1]['detected']}", file=sys.stderr)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "split": args.split, "runs": len(records), "detector": DETECTOR, "detector_hash": det, "generator_hash": gh,
        "generator_version": gen.GENERATOR_VERSION,
        "config": {"seeds": [min(gen.SPLIT_SEEDS[args.split]), max(gen.SPLIT_SEEDS[args.split])], "limit": args.limit,
                   "families": gen.families_for(args.split), "kind_weights": gen.KIND_WEIGHTS,
                   "conditions": gen.conditions_for(args.split), "warmup_s": gen.WARMUP_S, "eval_s": gen.EVAL_S,
                   "max_delay_s": gen.MAX_DELAY_S, "max_skew_s": gen.MAX_SKEW_S,
                   "engine": EngineConfig().__dict__, "anomaly_threshold": SHIPPED.threshold},
        "summary": summarise(records), "records": records,
    }
    name = f"{args.split}-{det}.json"
    (RESULTS / name).write_text(json.dumps(out, indent=1))
    with ledger.open("a") as f:
        f.write(json.dumps({"at": out["generated_at"], "split": args.split, "runs": len(records), "detector": DETECTOR,
                            "detector_hash": det,
                            "generator_hash": gh, "file": name, "note": args.note,
                            "kausalyx": out["summary"]["kausalyx"]}) + "\n")
    print(json.dumps(out["summary"]["kausalyx"], indent=1))
    print(json.dumps(out["summary"]["single_event_baseline"], indent=1))


if __name__ == "__main__":
    main()
