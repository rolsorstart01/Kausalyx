"""Development aid: print what the detector built for one run (incidents, events, edges, truth).
python -m kxbench.explain dev2 200017      (use dev/dev2 seeds only; never held-out or final seeds)"""
import sys

from . import generator as gen
from .harness import fleet_baseline

from kausalyx.correlation import EngineConfig
from kausalyx.pipeline import Pipeline
from kausalyx.policy import SandboxPolicy


def explain(split: str, seed: int) -> None:
    if split in ("heldout", "final2"):
        raise SystemExit("explain is for development splits only")
    run = gen.build_run(split, seed)
    p = Pipeline(fleet_baseline(run.warmup), EngineConfig(),
                 {x["sandbox_id"]: SandboxPolicy.from_dict(x) for x in run.policies}, allow_replay=True)
    for _, raw in run.events:
        p.ingest_raw(raw, simulated=True)
    t = run.truth
    atk = set(t["attack_event_ids"])
    print(f"{run.run_id} family={run.family} kind={run.kind} condition={run.condition} attack_agents={t['attack_agents']}")
    ev = p.engine.events
    t0 = min(e.event.ts for e in ev.values())
    def line(i):
        s = ev[i]; e = s.event
        return (f"  {'*' if i in atk else ' '} {e.ts - t0:8.1f} {e.agent_id:24} {e.event_type:14} {e.resource[:48]:48} "
                f"stg={s.stage} nov={int(s.novel)} rar={s.rarity:.2f} an={s.anomaly:.3f} f={[f.kind for f in s.findings]}")
    for inc in p.incidents.values():
        c = p.incident_cluster(inc.id)
        print(f"INCIDENT {inc.id} {inc.classification} score={inc.score} {c.breakdown if c else ''}")
        for i in sorted(inc.event_ids, key=lambda i: ev[i].event.ts):
            print(line(i))
        for r in (c.edges.values() if c else []):
            print(f"    edge {r.rule:24} {r.strength:.2f} {r.basis:8} {r.a} -> {r.b}")
    if t["coordinated"]:
        print("ATTACK EVENTS:")
        for i in sorted(atk & set(ev), key=lambda i: ev[i].event.ts):
            c = p.engine.cluster_of(i)
            print(line(i), "cluster=", c.id if c else None, c.classification if c else "", c.breakdown if c else "")


if __name__ == "__main__":
    explain(sys.argv[1], int(sys.argv[2]))
