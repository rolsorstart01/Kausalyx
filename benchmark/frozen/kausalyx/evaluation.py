"""Held-out evaluation on the synthetic environment.

Seeds 1000+ were never used while building or tuning anything (development used seeds 0-9, the model's
validation split used 500-509). Every number written by this module is computed here from the runs; nothing
is typed in by hand. Run:  python -m kausalyx.evaluation [--runs 50]

Questions answered:
  * Does Kausalyx raise a provisional coordinated incident for coordinated scenarios and not for the rest?
    (run-level precision / recall / false-positive rate)
  * Does a conventional single-event monitor (any event >= HIGH) catch the same coordinated runs?
  * How much of the injected chain ends up in the incident (event-level correlation precision / recall)?
  * Does the ladder classification of the injected activity match the scenario's label?
  * How early, in event time and in chain steps, does the provisional incident appear?
  * Is the reconstruction complete (right first event, all agents)?
  * Wall-clock ingest latency per event, and webhook notification latency to a local receiver.
  * Event-level precision / recall of the anomaly model alone on the test seeds.
"""

from __future__ import annotations

import argparse
import json
import statistics
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from . import simulator as sim
from .alerting import Notifier
from .correlation import Classification
from .db import Database
from .pipeline import Pipeline
from .policy import SandboxPolicy
from .reconstruct import reconstruct
from .schema import Severity
from .training import _f1_at, _labelled_scores, load_or_train

TEST_SEED0 = 1000
KEY = b"evaluation-signing-key"
OUT = Path(__file__).resolve().parents[2] / "docs" / "results"
LADDER = ["none", *Classification.ORDER]


class _Receiver(BaseHTTPRequestHandler):
    received: list[tuple[float, str]] = []

    def do_POST(self) -> None:  # noqa: N802
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        _Receiver.received.append((time.perf_counter(), json.loads(body)["incident_id"]))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a: Any) -> None:
        pass


def _pct(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def evaluate(runs: int = 50) -> dict[str, Any]:
    baseline = load_or_train()
    policies = {p["sandbox_id"]: SandboxPolicy.from_dict(p) for p in sim.DEFAULT_POLICIES}
    server = HTTPServer(("127.0.0.1", 0), _Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hook = f"http://127.0.0.1:{server.server_port}/hook"
    notifier = Notifier(Database(":memory:"), None, 0, "eval@localhost")
    notifier.db.set_config("destinations", [{"id": "eval", "channel": "webhook", "target": hook,
                                             "audience": "engineer", "min_severity": "informational"}])

    per: dict[str, dict[str, Any]] = {}
    ingest_lat: list[float] = []
    notify_lat: list[float] = []
    k_tp = k_fp = k_fn = k_tn = 0
    b_tp = b_fp = b_fn = b_tn = 0
    integrity_flagged = integrity_total = 0

    for name in sim.SCENARIOS:
        r = per.setdefault(name, {"runs": 0, "incident_runs": 0, "baseline_alert_on_injected_runs": 0,
                                  "baseline_alerts_total": 0, "class_correct": 0, "predicted": {},
                                  "corr_precision": [], "corr_recall": [], "latency_event_s": [],
                                  "chain_steps_at_detection": [], "chain_len": [], "first_event_correct": 0,
                                  "agents_complete": 0, "reconstructions": 0, "events": 0})
        for i in range(runs):
            run = sim.build(name, TEST_SEED0 + i, key=KEY)
            p = Pipeline(baseline, policies=policies, collector_keys={sim.SIM_SOURCE: KEY}, allow_replay=True)
            for raw in run.raw:
                t = time.perf_counter()
                res = p.ingest_raw(raw, simulated=True)
                ingest_lat.append(time.perf_counter() - t)
                for iid in res.incidents_created:  # notification latency, measured to a real local HTTP receiver
                    inc = p.incidents[iid]
                    t0 = time.perf_counter()
                    recon = reconstruct(p.engine, inc.event_ids, iid)
                    rec = notifier.notify({"id": iid, "status": "open"}, recon, "eval")
                    got = [ts for ts, x in _Receiver.received if x == iid]
                    if rec and rec[0]["status"] == "delivered" and got:
                        notify_lat.append(got[-1] - t0)
            r["runs"] += 1
            r["events"] += len(run.raw)
            eng = p.engine
            mal = {m for m in run.malicious_ids if m in eng.events}
            incs = list(p.incidents.values())
            hit = [inc for inc in incs if inc.event_ids & mal]
            r["incident_runs"] += bool(incs)

            alerts = [s for s in eng.events.values() if s.severity >= Severity.HIGH]
            r["baseline_alerts_total"] += len(alerts)
            b_hit = any(s.event.event_id in mal for s in alerts)
            r["baseline_alert_on_injected_runs"] += b_hit

            if name == "telemetry_manipulation":
                integrity_total += 1
                integrity_flagged += any(s.event.integrity.value == "invalid" for s in eng.events.values())

            # ladder classification of the injected activity
            classes = {c.classification for m in mal if (c := eng.cluster_of(m))}
            pred = max(classes, key=LADDER.index) if classes else "none"
            r["predicted"][pred] = r["predicted"].get(pred, 0) + 1
            r["class_correct"] += pred == run.expected

            if run.coordinated:
                k_tp += bool(hit); k_fn += not hit
                b_tp += b_hit; b_fn += not b_hit
                r["chain_len"].append(len(mal))
                if hit:
                    inc = hit[0]
                    r["corr_precision"].append(len(inc.event_ids & mal) / len(inc.event_ids))
                    r["corr_recall"].append(len(inc.event_ids & mal) / len(mal))
                    r["latency_event_s"].append(inc.detected_event_ts - min(eng.events[m].event.ts for m in mal))
                    r["chain_steps_at_detection"].append(sum(1 for m in mal if eng.events[m].event.ts <= inc.detected_event_ts))
                    recon = reconstruct(eng, inc.event_ids, inc.id)
                    first_mal = min(mal, key=lambda m: eng.events[m].event.ts)
                    r["reconstructions"] += 1
                    r["first_event_correct"] += recon["first_suspicious_event"]["event_id"] == first_mal
                    r["agents_complete"] += {a["agent_id"] for a in recon["agents"]} >= {eng.events[m].event.agent_id for m in mal}
            else:
                k_fp += bool(incs); k_tn += not incs
                b_fp += any(True for _ in alerts); b_tn += not alerts

    server.shutdown()
    test_rows = _labelled_scores(baseline, range(TEST_SEED0, TEST_SEED0 + 10))
    ap, ar, af = _f1_at(test_rows, baseline.threshold)

    scen = {}
    for name, r in per.items():
        scen[name] = {
            "runs": r["runs"], "events": r["events"], "expected": sim.build(name, 0).expected,
            "kausalyx_incident_rate": _rate(r["incident_runs"], r["runs"]),
            "baseline_alert_on_injected_rate": _rate(r["baseline_alert_on_injected_runs"], r["runs"]),
            "baseline_alerts_per_run": round(r["baseline_alerts_total"] / r["runs"], 2),
            "classification_accuracy": _rate(r["class_correct"], r["runs"]),
            "predicted": r["predicted"],
            "correlation_precision_mean": round(statistics.mean(r["corr_precision"]), 4) if r["corr_precision"] else None,
            "correlation_recall_mean": round(statistics.mean(r["corr_recall"]), 4) if r["corr_recall"] else None,
            "detection_latency_event_s_median": _pct(r["latency_event_s"], 0.5),
            "chain_steps_at_detection_median": _pct(r["chain_steps_at_detection"], 0.5),
            "chain_length_median": _pct(r["chain_len"], 0.5),
            "reconstruction_first_event_correct": _rate(r["first_event_correct"], r["reconstructions"]),
            "reconstruction_agents_complete": _rate(r["agents_complete"], r["reconstructions"]),
        }
    coordinated_runs = k_tp + k_fn
    other_runs = k_fp + k_tn
    return {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "data": "synthetic, simulated telemetry only (kausalyx.simulator)",
        "seeds": [TEST_SEED0, TEST_SEED0 + runs - 1], "runs_per_scenario": runs,
        "task": "flag coordinated multi-agent incidents (run level)",
        "kausalyx": {"tp": k_tp, "fp": k_fp, "fn": k_fn, "tn": k_tn, "precision": _rate(k_tp, k_tp + k_fp),
                     "recall": _rate(k_tp, coordinated_runs), "false_positive_rate": _rate(k_fp, other_runs)},
        "conventional_baseline": {
            "rule": "alert when any single event has severity >= high",
            "tp": b_tp, "fp": b_fp, "fn": b_fn, "tn": b_tn, "precision": _rate(b_tp, b_tp + b_fp),
            "recall": _rate(b_tp, coordinated_runs), "false_positive_rate": _rate(b_fp, other_runs),
            "note": "baseline TP = a high alert on an injected event; FP = any high alert in a non-coordinated run"},
        "integrity": {"tampered_runs": integrity_total, "tampering_flagged": integrity_flagged},
        "anomaly_model_test": {"threshold": baseline.threshold, "precision": ap, "recall": ar, "f1": af,
                               "seeds": [TEST_SEED0, TEST_SEED0 + 9]},
        "latency": {
            "ingest_ms_p50": round((_pct(ingest_lat, 0.5) or 0) * 1000, 3),
            "ingest_ms_p95": round((_pct(ingest_lat, 0.95) or 0) * 1000, 3),
            "ingest_ms_p99": round((_pct(ingest_lat, 0.99) or 0) * 1000, 3),
            "events": len(ingest_lat),
            "webhook_notification_ms_p50": round((_pct(notify_lat, 0.5) or 0) * 1000, 2),
            "webhook_notification_ms_p95": round((_pct(notify_lat, 0.95) or 0) * 1000, 2),
            "notifications": len(notify_lat),
            "note": "single process on the development machine; webhook receiver on 127.0.0.1",
        },
        "scenarios": scen,
    }


def _d(v: Any) -> str:
    return "-" if v is None else str(v)


def to_markdown(r: dict[str, Any]) -> str:
    k, b = r["kausalyx"], r["conventional_baseline"]
    L = ["# Evaluation results", "",
         f"Generated {r['generated']} by `python -m kausalyx.evaluation`. **Synthetic data only**: "
         f"{r['runs_per_scenario']} runs per scenario on held-out seeds {r['seeds'][0]}-{r['seeds'][1]}, "
         "never used during development or tuning. These numbers describe the simulator, not real-world attacks.", "",
         "## Coordinated-incident detection (run level)", "",
         "| | TP | FP | FN | TN | Precision | Recall | False-positive rate |", "|---|---|---|---|---|---|---|---|",
         f"| Kausalyx (provisional incident) | {k['tp']} | {k['fp']} | {k['fn']} | {k['tn']} | {k['precision']} | {k['recall']} | {k['false_positive_rate']} |",
         f"| Conventional single-event rule | {b['tp']} | {b['fp']} | {b['fn']} | {b['tn']} | {b['precision']} | {b['recall']} | {b['false_positive_rate']} |",
         "", f"Baseline rule: {b['rule']}. {b['note']}.", "",
         "## Per scenario", "",
         "| Scenario | Expected | Kausalyx incident rate | Classification accuracy | Predicted | Baseline alert on injected | Corr. precision | Corr. recall | Latency (event s, median) | Chain steps at detection / length | Recon. first event | Recon. agents |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, s in r["scenarios"].items():
        pred = ", ".join(f"{k2}: {v}" for k2, v in sorted(s["predicted"].items(), key=lambda x: -x[1]))
        steps = (f"{s['chain_steps_at_detection_median']} / {s['chain_length_median']}"
                 if s["chain_steps_at_detection_median"] is not None else "-")
        lat = s["detection_latency_event_s_median"]
        L.append(f"| {n} | {s['expected']} | {s['kausalyx_incident_rate']} | {s['classification_accuracy']} | {pred} | "
                 f"{s['baseline_alert_on_injected_rate']} | {_d(s['correlation_precision_mean'])} | "
                 f"{_d(s['correlation_recall_mean'])} | {_d(lat if lat is None else round(lat, 1))} | {steps} | "
                 f"{_d(s['reconstruction_first_event_correct'])} | {_d(s['reconstruction_agents_complete'])} |")
    a, lt, ig = r["anomaly_model_test"], r["latency"], r["integrity"]
    L += ["", "## Anomaly model alone (event level, test seeds)", "",
          f"Threshold {a['threshold']} (chosen on validation seeds 500-509): precision {a['precision']}, recall {a['recall']}, F1 {a['f1']}.",
          "", "## Integrity", "", f"Tampered records flagged in {ig['tampering_flagged']} of {ig['tampered_runs']} telemetry-manipulation runs.",
          "", "## Latency", "",
          f"Ingest + correlation per event: p50 {lt['ingest_ms_p50']} ms, p95 {lt['ingest_ms_p95']} ms, p99 {lt['ingest_ms_p99']} ms over {lt['events']} events.",
          f"Webhook notification (reconstruct + POST + receiver acknowledgement): p50 {lt['webhook_notification_ms_p50']} ms, "
          f"p95 {lt['webhook_notification_ms_p95']} ms over {lt['notifications']} notifications. {lt['note']}.", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=50)
    ap.add_argument("--render-only", action="store_true", help="re-render evaluation.md from the saved JSON")
    args = ap.parse_args()
    r = json.loads((OUT / "evaluation.json").read_text()) if args.render_only else evaluate(args.runs)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "evaluation.json").write_text(json.dumps(r, indent=2))
    (OUT / "evaluation.md").write_text(to_markdown(r))
    print(to_markdown(r))


if __name__ == "__main__":
    main()
