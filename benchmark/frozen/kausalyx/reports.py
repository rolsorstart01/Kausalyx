"""Technical and executive incident reports (Markdown)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _sim_banner(recon: dict[str, Any]) -> str:
    return "> **SIMULATED TELEMETRY** - this report is built from synthetic test data.\n\n" if recon.get("simulated") else ""


def technical_report(inc: dict[str, Any], recon: dict[str, Any], analyst: dict[str, Any] | None) -> str:
    L = [f"# Technical incident report - {inc['id']}", "", _sim_banner(recon),
         f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} by Kausalyx.", "",
         "| Field | Value |", "|---|---|",
         f"| Classification | {recon['classification']} |", f"| Severity | {recon['severity']} |",
         f"| Correlation score | {recon['score']:.2f} ({', '.join(f'{k}={v}' for k, v in recon['score_breakdown'].items())}) |",
         f"| Status | {inc.get('status')} |", f"| Assignee | {inc.get('assignee') or '-'} |",
         f"| First event | {recon['detection']['first_event_ts']} |",
         f"| Provisional incident raised (event time) | {recon['detection']['provisional_at_event_ts'] or '-'} |",
         "", "## Summary", "", recon["summary"], "",
         "## First suspicious event", "",
         f"`{recon['first_suspicious_event']['event_id']}` at {recon['first_suspicious_event']['ts']} by "
         f"{recon['first_suspicious_event']['agent_id']}: " + "; ".join(recon['first_suspicious_event']['reasons']), "",
         "## Event sequence", "",
         "| Time (UTC) | Event | Agent / sandbox | Type | Resource | Stage | Anomaly | Single-event severity | Source / integrity |",
         "|---|---|---|---|---|---|---|---|---|"]
    for t in recon["timeline"]:
        L.append(f"| {t['ts'][11:19]} | `{t['event_id']}` | {t['agent_id']} / {t['sandbox_id']} | {t['event_type']} | "
                 f"`{t['resource']}` | {t['stage'] or '-'} | {t['anomaly']:.3f} | {t['severity']} | {t['source']} / {t['integrity']} |")
    L += ["", "## Relationships (evidence)", "", "| Rule | From -> To | Basis | Strength | Evidence |", "|---|---|---|---|---|"]
    for r in recon["relationships"]:
        L.append(f"| {r['rule']} | `{r['a']}` -> `{r['b']}` | {r['basis']} | {r['strength']:.2f} | {r['evidence'].get('detail', '')} |")
    L += ["", "## Statements", ""]
    for s in recon["statements"]:
        ev = ", ".join(f"`{e}`" for e in s["evidence_events"]) or "-"
        L.append(f"- **{s['kind'].upper()}** {s['text']} (evidence: {ev})")
    L += ["", "## Security boundaries", ""]
    L += [f"- [{b['basis']}] {b['kind']}: {b['detail']} (`{b['event_id']}`)" for b in recon["boundaries_violated"]] or ["- none observed"]
    L += ["", "## Uncertainties", ""] + ([f"- {u['text']}" for u in recon["uncertainties"]] or ["- none recorded"])
    L += ["", "## Recommended next steps", ""] + [f"{i + 1}. {s}" for i, s in enumerate(recon["next_steps"])]
    if analyst:
        L += ["", f"## Analyst notes ({analyst['provider']}, untrusted model output)", "",
              analyst["output"]["summary"], ""]
        L += [f"- Q: {q}" for q in analyst["output"]["investigation_questions"]]
    L += ["", "## Baseline comparison", "",
          f"Single-event rules raised {recon['baseline_comparison']['single_event_alerts']} high/critical alert(s) on these "
          f"events; {recon['baseline_comparison']['events_below_alert_threshold']} event(s) stayed below the alert threshold."]
    return "\n".join(L) + "\n"


def executive_report(inc: dict[str, Any], recon: dict[str, Any]) -> str:
    agents = recon["agents"]
    hosts = sorted({a["host_id"] for a in agents})
    workloads = sorted({a["workload_id"] for a in agents})
    egress = [t for t in recon["timeline"] if t["stage"] == "egress" and t["category"] == "network"]
    impact = ("Possible data movement to an external endpoint was observed; contents are unknown."
              if egress else "No outbound data movement was observed in this incident.")
    L = [f"# Executive summary - {inc['id']}", "", _sim_banner(recon),
         f"**Assessment:** {recon['classification'].replace('_', ' ')}, severity **{recon['severity']}**. "
         "This is a provisional finding from correlated evidence; it has not been confirmed as malicious."
         if recon["classification"] != "confirmed_security_incident" else
         f"**Assessment:** confirmed security incident, severity **{recon['severity']}** (verified by an analyst).",
         "", "## What happened", "",
         f"{len(agents)} AI agents performed a sequence of individually low-risk actions that, together, resemble a "
         f"coordinated chain ({', '.join(recon['stages'])}). Conventional per-event monitoring raised "
         f"{recon['baseline_comparison']['single_event_alerts']} high-severity alert(s) on these events.",
         "", "## Affected systems", "",
         f"- Agents: {', '.join(a['agent_id'] for a in agents)}", f"- Workloads: {', '.join(workloads)}",
         f"- Hosts: {', '.join(hosts)}", f"- Resources involved: {len(recon['resources_affected'])}",
         "", "## Business impact", "", impact,
         "", "## Response status", "",
         f"- Status: {inc.get('status')}", f"- Owner: {inc.get('assignee') or 'unassigned'}",
         f"- Containment: {inc.get('containment') or 'none requested'}",
         "", "## Decisions needed", "",
         "- Approve or reject isolation of the involved workloads if not yet decided.",
         "- Confirm whether the external endpoint is a known business partner."]
    return "\n".join(L) + "\n"
