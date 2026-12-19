"""Development aid: one line per incident (rules, agents, stages) for many runs of a dev split.
python -m kxbench.triage dev2 200000 200120   (dev/dev2 only)"""
import sys
from collections import Counter

from . import generator as gen
from .harness import fleet_baseline

from kausalyx.correlation import EngineConfig
from kausalyx.pipeline import Pipeline
from kausalyx.policy import SandboxPolicy


def triage(split: str, lo: int, hi: int) -> None:
    if split in ("heldout", "final2"):
        raise SystemExit("triage is for development splits only")
    for seed in range(lo, hi):
        run = gen.build_run(split, seed)
        p = Pipeline(fleet_baseline(run.warmup), EngineConfig(),
                     {x["sandbox_id"]: SandboxPolicy.from_dict(x) for x in run.policies}, allow_replay=True)
        for _, raw in run.events:
            p.ingest_raw(raw, simulated=True)
        atk = set(run.truth["attack_event_ids"])
        incs = list(p.incidents.values())
        hit = any(inc.event_ids & atk for inc in incs)
        tag = ("TP" if hit else "FN") if run.truth["coordinated"] else ("FP" if incs else "TN")
        if tag in ("TP", "TN"):
            continue
        print(f"{tag} {seed} {run.family} {run.condition}")
        for inc in incs:
            c = p.incident_cluster(inc.id)
            rules = Counter(r.rule for r in c.edges.values()) if c else {}
            print(f"    {inc.score} agents={len(inc.agents)} stages={c.stages if c else ''} {dict(rules)}")
            print(f"      impact={c.impact if c else None}")


if __name__ == "__main__":
    triage(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
