"""Scorer for kxeval: ground truth + predictions -> metrics. Never imports the detector or the runner.

Whether something should have been detected comes only from the scenario labels in the truth files
(coordinated / single / benign). The detector's own classifications, scores and chain labels are
not used to decide correctness.

UNITS (the denominators)
  positive unit   one injected *coordinated* instance (malicious, two or more agents).
  negative unit   one injected *benign* instance, one injected *single-agent* instance, or the
                  background of one run (every run has exactly one background unit).
A run can hold several instances (unrelated incidents at the same time), so units, not runs,
are the primary denominators. Run-level figures are also reported for comparison with v2.

MATCHING
  A predicted incident *matches* an instance if it contains at least one delivered event of that
  instance. (Strict variant: it also contains events of at least two of the instance's agents.)
  Each predicted incident is attributed to: a coordinated instance if it matches one ("true");
  otherwise a negative instance it matches; otherwise "background".

DEFINITIONS
  TP  positive unit matched by at least one predicted incident
  FN  positive unit with no matching predicted incident
  FP  negative unit with at least one predicted incident attributed to it
      (benign/single instance: an incident matching it and no coordinated instance;
       background: an incident matching no instance at all)
  TN  negative unit with no predicted incident attributed to it
  recall = TP / (TP + FN)          precision = TP / (TP + FP)      F1 = 2TP / (2TP + FP + FN)
  false-positive rate (FPR) = FP / (FP + TN)                       FDR = FP / (TP + FP) = 1 - precision
  incident precision = predicted incidents attributed "true" / all predicted incidents
  latency = raised_at - first_t: delivery-clock time the first matching incident was raised minus
            the true time of the instance's first event (over TP units only)
    chain_wait     = true time of the triggering event - first_t   (waiting for the chain to unfold)
    delivery_delay = raised_at - true time of the triggering event  (telemetry delay of that event)
    excess         = raised_at - min_evidence_deliver_t             (time beyond the minimum defining
                     evidence; negative = raised before it)
  Percentiles are nearest-rank. Intervals are Wilson 95 %.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any, Callable, Iterable

DEFINITIONS = __doc__


# --------------------------------------------------------------------------- small stats
def rate(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def pct(xs: list[float], q: float, nd: int = 1) -> float | None:
    """Nearest-rank percentile."""
    if not xs:
        return None
    ys = sorted(xs)
    return round(ys[max(0, math.ceil(q * len(ys)) - 1)], nd)


def dist(xs: Iterable[float | None], nd: int = 1) -> dict[str, Any]:
    v = [x for x in xs if x is not None]
    return {"n": len(v), "median": pct(v, 0.5, nd), "p90": pct(v, 0.9, nd), "p95": pct(v, 0.95, nd),
            "mean": round(statistics.fmean(v), nd) if v else None, "max": round(max(v), nd) if v else None}


def confusion(tp: int, fn: int, fp: int, tn: int) -> dict[str, Any]:
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "positives": tp + fn, "negatives": fp + tn,
            "recall": rate(tp, tp + fn), "recall_ci95": wilson(tp, tp + fn),
            "precision": rate(tp, tp + fp), "f1": rate(2 * tp, 2 * tp + fp + fn),
            "fpr": rate(fp, fp + tn), "fpr_ci95": wilson(fp, fp + tn), "fdr": rate(fp, tp + fp)}


# --------------------------------------------------------------------------- per run
def score_run(truth: dict[str, Any], pred: dict[str, Any]) -> dict[str, Any]:
    insts = truth["instances"]
    incs = [dict(i, events=set(i["event_ids"])) for i in pred["incidents"]]
    high = set(pred.get("high_severity_event_ids", []))
    multi = len(insts) >= 2
    delivered = {i["instance_id"]: set(i["delivered_at"]) for i in insts}
    all_inst_events = set().union(*[set(i["event_ids"]) for i in insts]) if insts else set()

    attribution: dict[str, str] = {}
    for inc in incs:
        pos = [i for i in insts if i["coordinated"] and inc["events"] & delivered[i["instance_id"]]]
        neg = [i for i in insts if not i["coordinated"] and inc["events"] & delivered[i["instance_id"]]]
        attribution[inc["id"]] = ("true:" + pos[0]["instance_id"] if pos else
                                  "negative:" + neg[0]["instance_id"] if neg else "background")

    common = {"run_id": truth["run_id"], "condition": truth["condition"], "group": truth["condition_group"], "multi": multi}
    positives, negatives = [], []
    for i in insts:
        d = delivered[i["instance_id"]]
        evs = set(i["event_ids"])
        if i["coordinated"]:
            hits = [inc for inc in incs if inc["events"] & d]
            unit = common | {"family": i["family"], "timing": i["timing"], "n_agents": i["n_agents"],
                             "observable": i["observable"], "all_lost": i["all_lost"], "detected": bool(hits),
                             "baseline_detected": bool(high & d)}
            strict = [inc for inc in hits if len({i["agent_of"][e] for e in inc["events"] & evs}) >= 2]
            unit["detected_strict"] = bool(strict)
            timed = [inc for inc in hits if inc.get("raised_at") is not None]
            if timed:
                best = min(timed, key=lambda x: x["raised_at"])
                raised, trig = best["raised_at"], best.get("trigger_event_id")
                t_trig = i["true_ts"].get(trig)
                cover = max(hits, key=lambda x: len(x["events"] & d))
                unit |= {
                    "latency_s": round(raised - i["first_t"], 1),
                    "trigger_in_instance": t_trig is not None,
                    "chain_wait_s": round(t_trig - i["first_t"], 1) if t_trig is not None else None,
                    "delivery_delay_s": round(raised - t_trig, 1) if t_trig is not None else None,
                    "excess_s": (round(raised - i["min_evidence_deliver_t"], 1)
                                 if i["min_evidence_deliver_t"] is not None else None),
                    "span_s": round(i["last_t"] - i["first_t"], 1),
                    "event_recall": round(len(cover["events"] & d) / max(1, len(d)), 3),
                    "event_precision": round(len(cover["events"] & evs) / max(1, len(cover["events"])), 3),
                    "agent_recall": round(len({i["agent_of"][e] for e in cover["events"] & evs}) / max(1, i["n_agents"]), 3),
                    "first_event_found": min(d, key=lambda e: i["true_ts"][e]) in cover["events"] if d else False,
                }
            positives.append(unit)
        else:
            flagged = any(attribution[inc["id"]] == "negative:" + i["instance_id"] for inc in incs)
            negatives.append(common | {"family": i["family"], "kind": i["kind"], "flagged": flagged,
                                       "baseline_flagged": bool(high & d)})
    bg_flag = any(attribution[inc["id"]] == "background" for inc in incs)
    negatives.append(common | {"family": "background", "kind": "background", "flagged": bg_flag,
                               "baseline_flagged": bool(high - all_inst_events)})
    contaminated = sum(1 for inc in incs if attribution[inc["id"]].startswith("true:")
                       and any(inc["events"] & delivered[i["instance_id"]] for i in insts if not i["coordinated"]))
    has_pos = any(i["coordinated"] for i in insts)
    return {"run_id": truth["run_id"], "positives": positives, "negatives": negatives,
            "incidents": {"total": len(incs), "true": sum(1 for a in attribution.values() if a.startswith("true:")),
                          "negative": sum(1 for a in attribution.values() if a.startswith("negative:")),
                          "background": sum(1 for a in attribution.values() if a == "background"),
                          "true_with_negative_events": contaminated},
            "run_level": {"positive": has_pos, "detected": any(u["detected"] for u in positives) if has_pos else None,
                          "any_incident": bool(incs), "condition": truth["condition"]}}


# --------------------------------------------------------------------------- aggregation
def _pos_block(units: list[dict[str, Any]]) -> dict[str, Any]:
    tp = sum(1 for u in units if u["detected"])
    lat = [u for u in units if u.get("latency_s") is not None]
    return {"positives": len(units), "detected": tp, "recall": rate(tp, len(units)), "recall_ci95": wilson(tp, len(units)),
            "latency_s": dist(u["latency_s"] for u in lat)}


def _neg_block(units: list[dict[str, Any]]) -> dict[str, Any]:
    fp = sum(1 for u in units if u["flagged"])
    return {"negatives": len(units), "flagged": fp, "fpr": rate(fp, len(units)), "fpr_ci95": wilson(fp, len(units))}


def _by(units: list[dict[str, Any]], key: str, block: Callable[[list[dict[str, Any]]], dict[str, Any]]) -> dict[str, Any]:
    groups: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for u in units:
        groups[str(u[key])].append(u)
    return {k: block(v) for k, v in sorted(groups.items())}


def summarise(per_run: list[dict[str, Any]]) -> dict[str, Any]:
    pos = [u for r in per_run for u in r["positives"]]
    neg = [u for r in per_run for u in r["negatives"]]
    tp = sum(1 for u in pos if u["detected"])
    fp = sum(1 for u in neg if u["flagged"])
    tp_s = sum(1 for u in pos if u["detected_strict"])
    b_tp = sum(1 for u in pos if u["baseline_detected"])
    b_fp = sum(1 for u in neg if u["baseline_flagged"])
    runs = [r["run_level"] for r in per_run]
    r_tp = sum(1 for r in runs if r["positive"] and r["detected"])
    r_fn = sum(1 for r in runs if r["positive"] and not r["detected"])
    r_fp = sum(1 for r in runs if not r["positive"] and r["any_incident"])
    r_tn = sum(1 for r in runs if not r["positive"] and not r["any_incident"])
    inc = defaultdict(int)
    for r in per_run:
        for k, v in r["incidents"].items():
            inc[k] += v
    detected = [u for u in pos if u.get("latency_s") is not None]
    obs = [u for u in pos if u["observable"]]
    return {
        "units": confusion(tp, len(pos) - tp, fp, len(neg) - fp),
        "units_strict_two_agents": confusion(tp_s, len(pos) - tp_s, fp, len(neg) - fp),
        "runs": confusion(r_tp, r_fn, r_fp, r_tn) | {"runs": len(runs)},
        "single_event_baseline_units": confusion(b_tp, len(pos) - b_tp, b_fp, len(neg) - b_fp),
        "incidents": dict(inc) | {"incident_precision": rate(inc["true"], inc["total"])},
        "observable_positives": _pos_block(obs) | {"share_of_positives": rate(len(obs), len(pos))},
        "unobservable_positives": _pos_block([u for u in pos if not u["observable"]]),
        "latency": {
            "latency_s": dist(u["latency_s"] for u in detected),
            "chain_wait_s": dist(u["chain_wait_s"] for u in detected),
            "delivery_delay_s": dist(u["delivery_delay_s"] for u in detected),
            "excess_over_min_evidence_s": dist(u["excess_s"] for u in detected),
            "trigger_in_instance_rate": rate(sum(1 for u in detected if u["trigger_in_instance"]), len(detected)),
            "by_timing": {k: v["latency_s"] for k, v in _by(detected, "timing", _pos_block).items()},
            "by_condition_group": {k: v["latency_s"] for k, v in _by(detected, "group", _pos_block).items()},
        },
        "reconstruction": {k: dist((u[k] for u in detected), 3) for k in ("event_recall", "event_precision", "agent_recall")}
        | {"first_event_found_rate": rate(sum(1 for u in detected if u["first_event_found"]), len(detected))},
        "positives_by_family": _by(pos, "family", _pos_block),
        "positives_by_timing": _by(pos, "timing", _pos_block),
        "positives_by_n_agents": _by(pos, "n_agents", _pos_block),
        "positives_by_condition": _by(pos, "condition", _pos_block),
        "positives_by_condition_group": _by(pos, "group", _pos_block),
        "positives_by_multi_instance_run": _by(pos, "multi", _pos_block),
        "negatives_by_family": _by(neg, "family", _neg_block),
        "negatives_by_kind": _by(neg, "kind", _neg_block),
        "negatives_by_condition": _by(neg, "condition", _neg_block),
        "negatives_by_condition_group": _by(neg, "group", _neg_block),
        "negatives_by_multi_instance_run": _by(neg, "multi", _neg_block),
    }


def score(pred: dict[str, Any], truths: dict[str, dict[str, Any]]) -> dict[str, Any]:
    missing = sorted(set(truths) - set(pred["runs"]))
    if missing and not pred.get("limit"):
        raise ValueError(f"predictions missing {len(missing)} runs, e.g. {missing[:3]}")
    per_run = [score_run(truths[rid], pred["runs"][rid]) for rid in sorted(pred["runs"])]
    timing = [p["timing"] for p in pred["runs"].values()]
    stages: dict[str, float] = defaultdict(float)
    for t in timing:
        for k, v in t.get("stages_s", {}).items():
            stages[k] += v
    n_events = sum(t["events"] for t in timing)
    return {
        "format": "kxeval-metrics/1", "split": pred["split"], "detector": pred["detector"],
        "detector_hash": pred["detector_hash"], "engine_overrides": pred.get("engine_overrides", {}),
        "dataset": pred["dataset"], "runs_scored": len(per_run), "definitions": DEFINITIONS,
        "summary": summarise(per_run),
        "processing": {"events": n_events, "wall_s": round(sum(t["wall_s"] for t in timing), 3),
                       "us_per_event": round(1e6 * sum(t["wall_s"] for t in timing) / max(1, n_events), 2),
                       "ingest_ms_p50_median": dist(t["ingest_ms_p50"] for t in timing)["median"],
                       "ingest_ms_max": max((t["ingest_ms_max"] or 0) for t in timing) if timing else None,
                       "stage_us_per_event": {k: round(1e6 * v / max(1, n_events), 2) for k, v in sorted(stages.items())}},
        "per_run": per_run,
    }
