"""Human-readable reports from kxeval metrics files. Never imports the detector."""

from __future__ import annotations

from typing import Any


def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "–"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def _ci(c: list[float] | None) -> str:
    return f"{c[0]:.3f}–{c[1]:.3f}" if c else "–"


def _lat(d: dict[str, Any]) -> str:
    return f"{_f(d['median'], 1)} / {_f(d['p90'], 1)} / {_f(d['p95'], 1)} (n={d['n']})"


def confusion_table(name: str, c: dict[str, Any]) -> list[str]:
    return [f"**{name}**", "", "| | predicted incident | no incident |", "|---|---:|---:|",
            f"| positive units ({c['positives']}) | TP {c['tp']} | FN {c['fn']} |",
            f"| negative units ({c['negatives']}) | FP {c['fp']} | TN {c['tn']} |", "",
            f"recall {_f(c['recall'])} (95% CI {_ci(c['recall_ci95'])}) · precision {_f(c['precision'])} · "
            f"F1 {_f(c['f1'])} · FPR {_f(c['fpr'])} (95% CI {_ci(c['fpr_ci95'])}) · FDR {_f(c['fdr'])}", ""]


def render(m: dict[str, Any], title: str | None = None, per_run_detail: bool | None = None) -> str:
    s = m["summary"]
    per_run_detail = m["split"] == "dev" if per_run_detail is None else per_run_detail
    out = [f"# {title or 'kxeval results'}: split `{m['split']}`, detector `{m['detector']}` ({m['detector_hash']})", "",
           f"Dataset {m['dataset']['dataset_version']} · generator {m['dataset']['generator_version']} · scenario set "
           f"{m['dataset']['scenario_set_hash']} · split digest `{m['dataset']['split_digest'][:16]}` · runs scored: {m['runs_scored']}",
           ""]
    if m.get("engine_overrides"):
        out += [f"Engine overrides: `{m['engine_overrides']}`", ""]
    out += ["All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.", "",
            "## Headline (unit level)", ""]
    out += confusion_table("Kausalyx, units (positive = coordinated instance)", s["units"])
    out += confusion_table("Kausalyx, strict match (incident covers 2+ of the chain's agents)", s["units_strict_two_agents"])
    out += confusion_table("Single-event baseline (any HIGH event), units", s["single_event_baseline_units"])
    r = s["runs"]
    out += ["**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**",
            "", f"runs {r['runs']} · TP {r['tp']} FN {r['fn']} FP {r['fp']} TN {r['tn']} · recall {_f(r['recall'])} · "
                f"precision {_f(r['precision'])} · F1 {_f(r['f1'])} · FPR {_f(r['fpr'])}", ""]
    i = s["incidents"]
    out += [f"**Predicted incidents**: {i.get('total', 0)} total; {i.get('true', 0)} attributed to a coordinated instance, "
            f"{i.get('negative', 0)} to a benign/single instance, {i.get('background', 0)} to background only; "
            f"incident precision {_f(i['incident_precision'])}. True incidents that also absorbed benign/single events: "
            f"{i.get('true_with_negative_events', 0)}.", ""]
    o, u = s["observable_positives"], s["unobservable_positives"]
    out += [f"**Observability**: {o['positives']} of {o['positives'] + u['positives']} positive units had their minimum "
            f"defining evidence delivered (share {_f(o['share_of_positives'])}). Recall on observable units {_f(o['recall'])} "
            f"({o['detected']}/{o['positives']}); on unobservable units {_f(u['recall'])} ({u['detected']}/{u['positives']}).", ""]
    L = s["latency"]
    out += ["## Latency (detected positive units; seconds; median / p90 / p95)", "",
            "| measure | median / p90 / p95 |", "|---|---|",
            f"| total latency (raised − first event) | {_lat(L['latency_s'])} |",
            f"| chain wait (trigger event − first event, true time) | {_lat(L['chain_wait_s'])} |",
            f"| delivery delay of the trigger event | {_lat(L['delivery_delay_s'])} |",
            f"| excess over minimum defining evidence | {_lat(L['excess_over_min_evidence_s'])} |", "",
            f"Trigger event belongs to the instance in {_f(L['trigger_in_instance_rate'])} of detections.", "",
            "| timing profile | latency median / p90 / p95 |", "|---|---|"]
    out += [f"| {k} | {_lat(v)} |" for k, v in L["by_timing"].items()]
    out += ["", "| condition group | latency median / p90 / p95 |", "|---|---|"]
    out += [f"| {k} | {_lat(v)} |" for k, v in L["by_condition_group"].items()]
    rc = s["reconstruction"]
    out += ["", f"**Reconstruction** (detected units, medians): event recall {_f(rc['event_recall']['median'])}, "
                f"event precision {_f(rc['event_precision']['median'])}, agent recall {_f(rc['agent_recall']['median'])}, "
                f"first event found {_f(rc['first_event_found_rate'])}.", ""]

    def pos_table(name: str, d: dict[str, Any]) -> list[str]:
        rows = [f"## Positives by {name}", "", f"| {name} | recall | detected / positives | 95% CI | latency median / p90 / p95 |",
                "|---|---:|---:|---|---|"]
        return rows + [f"| {k} | {_f(v['recall'])} | {v['detected']} / {v['positives']} | {_ci(v['recall_ci95'])} | "
                       f"{_lat(v['latency_s'])} |" for k, v in d.items()] + [""]

    def neg_table(name: str, d: dict[str, Any]) -> list[str]:
        rows = [f"## Negatives by {name}", "", f"| {name} | FPR | flagged / negatives | 95% CI |", "|---|---:|---:|---|"]
        return rows + [f"| {k} | {_f(v['fpr'])} | {v['flagged']} / {v['negatives']} | {_ci(v['fpr_ci95'])} |"
                       for k, v in d.items()] + [""]

    out += pos_table("family", s["positives_by_family"]) + neg_table("family", s["negatives_by_family"])
    out += pos_table("condition group", s["positives_by_condition_group"]) + neg_table("condition group", s["negatives_by_condition_group"])
    out += pos_table("condition", s["positives_by_condition"]) + neg_table("condition", s["negatives_by_condition"])
    out += pos_table("timing", s["positives_by_timing"]) + pos_table("n_agents", s["positives_by_n_agents"])
    out += pos_table("multi-instance run", s["positives_by_multi_instance_run"])
    out += neg_table("multi-instance run", s["negatives_by_multi_instance_run"])
    p = m["processing"]
    out += ["## Processing cost (wall clock, this machine; not reproducible bit-for-bit)", "",
            f"{p['events']} delivered events in {p['wall_s']} s: {p['us_per_event']} µs per event; per-event p50 "
            f"{p['ingest_ms_p50_median']} ms; worst single event {p['ingest_ms_max']} ms.", "",
            "| stage | µs per event |", "|---|---:|"]
    out += [f"| {k} | {v} |" for k, v in p["stage_us_per_event"].items()]
    if per_run_detail:
        out += ["", "## Missed positive units (dev only)", "", "| run | family | timing | condition | observable |", "|---|---|---|---|---|"]
        out += [f"| {u['run_id']} | {u['family']} | {u['timing']} | {u['condition']} | {u['observable']} |"
                for r in m["per_run"] for u in r["positives"] if not u["detected"]]
        out += ["", "## Flagged negative units (dev only)", "", "| run | family | condition |", "|---|---|---|"]
        out += [f"| {u['run_id']} | {u['family']} | {u['condition']} |"
                for r in m["per_run"] for u in r["negatives"] if u["flagged"]]
    out += ["", "## Definitions", "", "```", m["definitions"].strip(), "```", ""]
    return "\n".join(out)


def compare(a: dict[str, Any], b: dict[str, Any], la: str = "before", lb: str = "after") -> str:
    def row(name: str, x: Any, y: Any, nd: int = 3) -> str:
        d = (y - x) if isinstance(x, (int, float)) and isinstance(y, (int, float)) else None
        return f"| {name} | {_f(x, nd)} | {_f(y, nd)} | {('+' if d and d > 0 else '') + _f(d, nd) if d is not None else '–'} |"

    sa, sb = a["summary"], b["summary"]
    ua, ub = sa["units"], sb["units"]
    la_, lb_ = sa["latency"]["latency_s"], sb["latency"]["latency_s"]
    out = [f"| metric ({a['split']}) | {la} ({a['detector_hash']}) | {lb} ({b['detector_hash']}) | change |", "|---|---:|---:|---:|"]
    for k in ("tp", "fn", "fp", "tn"):
        out.append(row(k.upper(), ua[k], ub[k], 0))
    for k in ("recall", "precision", "f1", "fpr"):
        out.append(row(k, ua[k], ub[k]))
    out.append(row("incident precision", sa["incidents"]["incident_precision"], sb["incidents"]["incident_precision"]))
    for k in ("median", "p90", "p95"):
        out.append(row(f"latency {k} (s)", la_[k], lb_[k], 1))
    out.append(row("excess over min evidence, median (s)", sa["latency"]["excess_over_min_evidence_s"]["median"],
                   sb["latency"]["excess_over_min_evidence_s"]["median"], 1))
    out += ["", f"| family | {la} | {lb} |", "|---|---|---|"]
    fams = sorted(set(sa["positives_by_family"]) | set(sb["positives_by_family"]))
    for f in fams:
        x, y = sa["positives_by_family"].get(f), sb["positives_by_family"].get(f)
        out.append(f"| {f} (recall) | {_f(x and x['recall'])} ({x and x['detected']}/{x and x['positives']}) | "
                   f"{_f(y and y['recall'])} ({y and y['detected']}/{y and y['positives']}) |")
    for f in sorted(set(sa["negatives_by_family"]) | set(sb["negatives_by_family"])):
        x, y = sa["negatives_by_family"].get(f), sb["negatives_by_family"].get(f)
        out.append(f"| {f} (FPR) | {_f(x and x['fpr'])} ({x and x['flagged']}/{x and x['negatives']}) | "
                   f"{_f(y and y['fpr'])} ({y and y['flagged']}/{y and y['negatives']}) |")
    out += ["", f"| condition group | {la} recall / FPR | {lb} recall / FPR |", "|---|---|---|"]
    for g in sorted(sa["positives_by_condition_group"]):
        out.append(f"| {g} | {_f(sa['positives_by_condition_group'][g]['recall'])} / {_f(sa['negatives_by_condition_group'][g]['fpr'])} | "
                   f"{_f(sb['positives_by_condition_group'][g]['recall'])} / {_f(sb['negatives_by_condition_group'][g]['fpr'])} |")
    return "\n".join(out) + "\n"
