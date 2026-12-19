"""Why did the detector miss? For each missed coordinated run in a results file, inspect the clusters
the attack events ended up in.  python -m kxbench.misses results/heldout-<hash>.json"""
import collections
import json
import sys

from . import generator as gen
from .harness import fleet_baseline  # also puts backend/ on sys.path

from kausalyx.correlation import EngineConfig
from kausalyx.pipeline import Pipeline
from kausalyx.policy import SandboxPolicy


def reason(run) -> str:
    p = Pipeline(fleet_baseline(run.warmup), EngineConfig(),
                 {x["sandbox_id"]: SandboxPolicy.from_dict(x) for x in run.policies}, allow_replay=True)
    for _, raw in run.events:
        p.ingest_raw(raw, simulated=True)
    atk = set(run.truth["attack_event_ids"]) - set(run.truth["attack_dropped"])
    clusters = {}
    for i in atk:
        c = p.engine.cluster_of(i) if i in p.engine.events else None
        if c is not None:
            clusters[c.id] = c
    if not clusters:
        return "no attack event was notable enough to cluster"
    best = max(clusters.values(), key=lambda c: (c.breakdown.get("stages_in_order", 0), c.score))
    split = "split across clusters; " if len(clusters) > 1 else ""
    in_order = best.breakdown.get("stages_in_order", 0)
    if len(best.agents) < 2:
        return split + "best cluster has one agent"
    if in_order < 3:
        return split + f"best cluster has {in_order} stages in kill-chain order (needs 3)"
    return split + f"best cluster score {best.score:.2f} below 0.60"


def main() -> None:
    d = json.load(open(sys.argv[1]))
    counts, rows = collections.Counter(), []
    for r in d["records"]:
        if r["coordinated"] and not r["detected"]:
            split, seed = r["run_id"].rsplit("-", 1)
            why = reason(gen.build_run(split, int(seed)))
            counts[why] += 1
            rows.append((r["run_id"], r["family"], r["condition"], why))
    for row in rows:
        print(*row, sep=" | ")
    print(json.dumps(counts.most_common(), indent=1))


if __name__ == "__main__":
    main()
