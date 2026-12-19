"""Event generation and ground truth for kxeval (dataset kxeval-4; v3 frozen copy in gen3/).

INDEPENDENCE RULE: standard library only; never imports `kausalyx`.

build_run(split, seed) is a pure function of (split, seed) and the code version. It returns
  stream  what a detector may see: attack-free warm-up events, the evaluation events in
          *delivery* order with their delivery times, and operator-style sandbox allow-lists
          derived from the warm-up. No labels, no scenario names, no instance markers.
  truth   what only the scorer may see: every injected instance with its label, its event ids,
          true times, which of its events were lost, and its minimum defining evidence.

Event ids are assigned after all events are sorted by true time, so an id never reveals which
events were injected. tests/test_kxeval_*.py check determinism, label isolation and split hygiene.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from . import scenarios as sc
from .world import Agent, Step, World, background, make_world

GENERATOR_VERSION = "4.0.0"
RNG_PREFIX = "kxeval4"
SOURCE = "eval-collector"
WARMUP_S = 7200.0
EVAL_MIN_S = 5400.0
TAIL_S = 900.0
MAX_SKEW_S = 20.0

KIND_WEIGHTS = {"coordinated": 0.38, "single": 0.12, "benign": 0.30, "normal": 0.20}
EXTRA_INSTANCES = {0: 0.65, 1: 0.25, 2: 0.10}        # additional, unrelated instances in the same run
EXTRA_KIND_WEIGHTS = {"coordinated": 0.40, "benign": 0.45, "single": 0.15}

# Telemetry conditions. All but "clean" add per-host clock skew of up to +-MAX_SKEW_S.
CONDITIONS: dict[str, dict[str, Any]] = {
    "clean": {},
    "duplicates": {"dup": 0.05},
    "lossy": {"drop": 0.10, "dup": 0.01},
    "out_of_order": {"delay_p": 0.25, "delay_max": 300.0, "dup": 0.01},
    "late_heavy": {"delay_p": 0.40, "delay_max": 900.0, "dup": 0.01},
    "host_lag": {"host_lag": [60.0, 240.0]},          # one host's stream arrives late as a whole (backlog)
    "collector_outage": {"outage": [600.0, 1500.0]},   # one host's collector is dark; its events are lost
    "dns_blind": {"no_dns": True},                     # no DNS telemetry at all, like the real host collector
    "key_step_missing": {"drop_defining": True},       # one defining step of every instance is lost
    # kxeval-4
    "dns_late": {"dns_delay": [30.0, 600.0], "dns_dup": 0.3},  # DNS from batched resolver logs: late, often repeated
    "clock_skew_heavy": {"skew": 60.0},                # host clocks up to +-60 s apart, delivery otherwise normal
}
CONDITION_GROUP = {"clean": "complete", "duplicates": "complete",
                   "lossy": "missing", "collector_outage": "missing", "dns_blind": "missing", "key_step_missing": "missing",
                   "out_of_order": "delayed", "late_heavy": "delayed", "host_lag": "delayed",
                   "dns_late": "delayed", "clock_skew_heavy": "complete"}


@dataclass
class Run:
    run_id: str
    stream: dict[str, Any]
    truth: dict[str, Any]


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def _weighted(rng: random.Random, table: dict[Any, float]) -> Any:
    return rng.choices(list(table), weights=list(table.values()))[0]


# --------------------------------------------------------------------------- composition
def _actors(w: World, rng: random.Random, fam: sc.Family, used: set[str]) -> list[Agent] | None:
    lo, hi = fam.agents
    hi = min(hi, len(w.agents))
    if hi < lo:
        return None
    n = rng.randint(lo, hi)
    if fam.name == "lineage_pivot":  # a process tree cannot span hosts
        by_host: dict[str, list[Agent]] = {}
        for a in w.agents:
            by_host.setdefault(a.host, []).append(a)
        hosts = [h for h, v in by_host.items() if len(v) >= 2]
        return rng.sample(by_host[rng.choice(hosts)], 2) if hosts else None
    fresh = [a for a in w.agents if a.agent_id not in used]
    pool = fresh if len(fresh) >= n else list(w.agents)  # unrelated instances use other agents when possible
    if fam.maintenance_slot is not None:  # the family needs the operator-declared auditor in a given slot
        aud = [a for a in w.agents if a.agent_id in w.maintenance]
        if not aud:
            return None
        rest = [a for a in pool if a.agent_id not in w.maintenance]
        if len(rest) < n - 1:
            return None
        picked = rng.sample(rest, n - 1)
        picked.insert(fam.maintenance_slot, rng.choice(aud))
        return picked
    return rng.sample(pool, n)


def _place(plan: sc.Plan, rng: random.Random, start: float, timing: str) -> list[tuple[Agent, float, Step, list[str]]]:
    out: list[tuple[Agent, float, Step, list[str]]] = []
    ends: list[float] = []
    for i, hop in enumerate(plan.hops):
        if hop.anchor is None:
            t = start + (rng.uniform(0, 120) if i else 0.0)
        else:
            ref = ends[i - 1 if hop.anchor == -1 else hop.anchor]
            gap = {"hop": sc.TIMING[timing], "short": (0.0, 60.0), "wave": (600.0, 1800.0)}[hop.gap]
            t = ref + rng.uniform(*gap) + (rng.uniform(0, 90) if hop.anchor != -1 and hop.anchor != i - 1 else 0.0)
        for s, tags in hop.steps:
            out.append((hop.actor, t, s, tags))
            t += rng.uniform(*sc.WITHIN[timing])
        ends.append(t)
    return out


def compose(split: str, w: World, rng: random.Random) -> list[dict[str, Any]]:
    """Choose the run's instances (possibly none) and place them in time."""
    fams = sc.families_for(split)
    kind = _weighted(rng, KIND_WEIGHTS)
    if kind == "normal":
        return []
    kinds = [kind] + [_weighted(rng, EXTRA_KIND_WEIGHTS) for _ in range(_weighted(rng, EXTRA_INSTANCES))]
    used: set[str] = set()
    out = []
    for k in kinds:
        for _ in range(10):  # re-draw a family whose actors cannot be found in this fleet
            fam = sc.FAMILIES[rng.choice(fams[k])]
            actors = _actors(w, rng, fam, used)
            if actors:
                break
        else:
            continue
        timing = _weighted(rng, {t: sc.TIMING_WEIGHTS[t] for t in fam.timings})
        plan = fam.build(w, rng, actors)
        placed = _place(plan, rng, WARMUP_S + rng.uniform(300, 2700), timing)
        used |= {a.agent_id for a in plan.agents}
        out.append({"family": fam.name, "kind": fam.kind, "timing": timing,
                    "agents": sorted({a.agent_id for a, *_ in placed}), "placed": placed})
    return out


# --------------------------------------------------------------------------- emission and delivery
def _raw(a: Agent, s: Step) -> dict[str, Any]:
    meta = {"role": a.role, "pid": a.pid, **s["meta"], "collector_instance": f"{SOURCE}@{a.host}"}
    return {"agent_id": a.agent_id, "workload_id": a.workload, "sandbox_id": a.sandbox, "host_id": a.host,
            "category": s["category"], "event_type": s["event_type"], "resource": s["resource"], "action": s["action"],
            "expected_policy": "unspecified", "observed": f"{s['action']} {s['resource']}"[:200], "source": SOURCE,
            "metadata": meta}


def _policies(warm: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Allow-lists an operator would write from the fleet's normal behaviour (directory globs, hosts, tools)."""
    pol: dict[str, dict[str, set[str]]] = {}
    for r in warm:
        p = pol.setdefault(r["sandbox_id"], {"read": set(), "write": set(), "egress": set(), "tools": set()})
        res = r["resource"]
        if r["category"] == "file" and res.startswith("/"):
            p["write" if r["event_type"] == "file_write" else "read"].add(res.rsplit("/", 1)[0] + "/*")
        elif r["category"] == "network":
            p["egress"].add(res.split(":")[0])
        elif r["category"] == "tool":
            p["tools"].add(res)
    return [{"sandbox_id": sb, "read_paths": sorted(p["read"]), "write_paths": sorted(p["write"]),
             "egress_hosts": sorted(p["egress"]), "allowed_tools": sorted(p["tools"])} for sb, p in sorted(pol.items())]


def _iso(t0: datetime, t: float) -> str:
    return (t0 + timedelta(seconds=t)).isoformat()


def _min_evidence(inst: dict[str, Any], delivered_at: dict[str, float]) -> float | None:
    """Earliest delivery time at which one cross-agent link (both ends) and an impact at or after the
    link's receiving end have all been delivered. Defined from scenario tags only."""
    tags, ts, agent = inst["tags"], inst["true_ts"], inst["agent_of"]
    ends: dict[str, dict[str, list[str]]] = {}
    impacts = [e for e, tg in tags.items() if "impact" in tg and e in delivered_at]
    for e, tg in tags.items():
        if e not in delivered_at:
            continue
        for t in tg:
            if t.startswith("link:"):
                _, lid, side = t.split(":")
                ends.setdefault(lid, {"out": [], "in": []})[side].append(e)
    best: float | None = None
    for lid, sides in ends.items():
        for o in sides["out"]:
            for i in sides["in"]:
                if agent[o] == agent[i]:
                    continue
                for m in impacts:
                    if ts[m] >= ts[i]:
                        cand = max(delivered_at[o], delivered_at[i], delivered_at[m])
                        best = cand if best is None else min(best, cand)
    return best


def build_run(split: str, seed: int) -> Run:
    rng = random.Random(f"{RNG_PREFIX}:{split}:{seed}")
    run_id = f"{split}-{seed:04d}"
    w = make_world(rng)
    t0 = datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc) + timedelta(days=rng.randint(0, 300), minutes=rng.randint(0, 600))
    condition = rng.choice(list(CONDITIONS))
    cond = CONDITIONS[condition]

    warm_placed = background(w, rng, 0.0, WARMUP_S)
    instances = compose(split, w, rng)
    last = max((t for inst in instances for _, t, _, _ in inst["placed"]), default=0.0)
    eval_end = max(WARMUP_S + EVAL_MIN_S, last + TAIL_S)
    eval_placed = [(a, t, s, None) for a, t, s in background(w, rng, WARMUP_S, eval_end)]
    for k, inst in enumerate(instances):
        eval_placed += [(a, t, s, (k, tags)) for a, t, s, tags in inst["placed"]]

    # Ids follow true time only, so they reveal nothing about which events were injected.
    def emit(placed: list[Any], prefix: str) -> list[tuple[float, dict[str, Any], Any]]:
        placed = sorted(placed, key=lambda x: x[1])
        return [(t, {"event_id": f"{prefix}{n:06d}"} | _raw(a, s), mark) for n, (a, t, s, mark) in enumerate(placed, 1)]

    tag = f"x{seed}"
    warm = emit([(a, t, s, None) for a, t, s in warm_placed], f"{tag}w")
    evs = emit(eval_placed, f"{tag}e")

    # The collector cannot see what it cannot see: unobservable events never get a sequence number.
    unobservable = {r["event_id"] for _, r, _ in warm + evs if cond.get("no_dns") and r["category"] == "dns"}
    seq: dict[str, int] = {}
    for _, r, _ in warm + evs:
        if r["event_id"] in unobservable:
            continue
        inst_name = r["metadata"]["collector_instance"]
        seq[inst_name] = seq.get(inst_name, 0) + 1
        r["metadata"]["seq"] = seq[inst_name]

    sk = cond.get("skew", MAX_SKEW_S)
    skew = {h: (rng.uniform(-sk, sk) if condition != "clean" else 0.0) for h in w.hosts}
    outage = None
    if "outage" in cond:
        o0 = WARMUP_S + rng.uniform(0, EVAL_MIN_S * 0.6)
        outage = [rng.choice(w.hosts), o0, o0 + rng.uniform(*cond["outage"])]
    lag = None
    if "host_lag" in cond:
        lag = [rng.choice(w.hosts), rng.uniform(*cond["host_lag"])]
    defining_drop: set[str] = set()
    if cond.get("drop_defining"):
        for k, inst in enumerate(instances):
            ids = [r["event_id"] for _, r, m in evs if m and m[0] == k]
            defining = [r["event_id"] for _, r, m in evs if m and m[0] == k and m[1]]
            if ids:
                defining_drop.add(rng.choice(defining or ids))

    delivered: list[tuple[float, dict[str, Any]]] = []
    lost: dict[str, str] = {}
    first_delivery: dict[str, float] = {}
    true_t: dict[str, float] = {}
    for t, r, _ in evs:
        eid = r["event_id"]
        true_t[eid] = t
        reason = ("unobservable" if eid in unobservable else
                  "defining_step_lost" if eid in defining_drop else
                  "outage" if outage and r["host_id"] == outage[0] and outage[1] <= t < outage[2] else
                  "dropped" if rng.random() < cond.get("drop", 0.0) else None)
        if reason:
            lost[eid] = reason
            continue
        delay = rng.uniform(0.2, 2.0)
        if rng.random() < cond.get("delay_p", 0.0):
            delay += rng.uniform(5.0, cond["delay_max"])
        if lag and r["host_id"] == lag[0]:
            delay += lag[1]
        if "dns_delay" in cond and r["category"] == "dns":
            delay += rng.uniform(*cond["dns_delay"])
        out = dict(r, timestamp=_iso(t0, t + skew[r["host_id"]]))
        delivered.append((round(t + delay, 3), out))
        first_delivery[eid] = round(t + delay, 3)
        if rng.random() < cond.get("dup", 0.0) or (r["category"] == "dns" and rng.random() < cond.get("dns_dup", 0.0)):
            delivered.append((round(t + delay + rng.uniform(1.0, 60.0), 3), out))
    delivered.sort(key=lambda x: (x[0], x[1]["event_id"]))
    warm_rows = [dict(r, timestamp=_iso(t0, t)) for t, r, _ in warm if r["event_id"] not in unobservable]

    truth_instances = []
    for k, inst in enumerate(instances):
        mine = [(r["event_id"], t, r["agent_id"], m[1]) for t, r, m in evs if m and m[0] == k]
        rec = {"instance_id": f"{run_id}/i{k}", "family": inst["family"], "kind": inst["kind"],
               "coordinated": inst["kind"] == "coordinated", "malicious": inst["kind"] in ("coordinated", "single"),
               "timing": inst["timing"], "agents": inst["agents"], "n_agents": len(inst["agents"]),
               "event_ids": [e for e, *_ in mine], "true_ts": {e: round(t, 3) for e, t, *_ in mine},
               "agent_of": {e: a for e, _, a, _ in mine}, "tags": {e: tg for e, _, _, tg in mine if tg},
               "lost": {e: lost[e] for e, *_ in mine if e in lost},
               "delivered_at": {e: first_delivery[e] for e, *_ in mine if e in first_delivery}}
        rec["first_t"] = min(rec["true_ts"].values())
        rec["last_t"] = max(rec["true_ts"].values())
        rec["min_evidence_deliver_t"] = _min_evidence(rec, rec["delivered_at"]) if rec["coordinated"] else None
        rec["observable"] = rec["min_evidence_deliver_t"] is not None if rec["coordinated"] else None
        rec["all_lost"] = len(rec["lost"]) == len(rec["event_ids"])
        truth_instances.append(rec)

    # Operator context: what a deployment declares in configuration (here, the scheduled audit identity).
    stream = {"run_id": run_id, "format": "kxeval-stream/2", "warmup": warm_rows,
              "deliveries": [[t, r] for t, r in delivered], "policies": _policies(warm_rows),
              "context": {"maintenance_agents": sorted(w.maintenance)}}
    truth = {"run_id": run_id, "split": split, "seed": seed, "condition": condition,
             "condition_group": CONDITION_GROUP[condition], "condition_params": cond, "t0": t0.isoformat(),
             "agents": [a.agent_id for a in w.agents], "n_agents": len(w.agents), "n_hosts": len(w.hosts),
             "outage": outage, "host_lag": lag, "maintenance_agents": sorted(w.maintenance), "instances": truth_instances,
             "n_warmup": len(warm_rows), "n_events": len(evs), "n_delivered": len(delivered), "n_lost": len(lost),
             "eval_start_t": WARMUP_S, "eval_end_t": eval_end}
    return Run(run_id, stream, truth)
