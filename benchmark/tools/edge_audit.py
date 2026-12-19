"""Edge-direction audit: replays a kxeval split through the detector and counts relationships whose target
event is timestamped before their source event.

    python tools/edge_audit.py dev [--limit N]

Expected for v1: every such edge belongs to a directional rule (data_handoff, permission_enables,
dns_resolution, followed) and carries order_uncertain=True with |dt| within the clock skew between its hosts.
Symmetric rules must show none. Refuses the held-out test split.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kxeval import datasets as ds  # noqa: E402
from kxeval.detect import Detector  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["dev", "val"])
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    det = Detector("current")
    stats: collections.Counter[str] = collections.Counter()
    worst: dict[str, float] = {}
    for rid in ds.run_ids(a.split)[: a.limit]:
        st = ds.load_stream(a.split, rid)
        pipe = det.pipeline.Pipeline(det.fleet_baseline(st["warmup"]), det.correlation.EngineConfig(),
                                     {p["sandbox_id"]: det.policy.SandboxPolicy.from_dict(p) for p in st["policies"]},
                                     allow_replay=True)
        for _, raw in st["deliveries"]:
            pipe.ingest_raw(raw, simulated=True)
        eng = pipe.engine
        seen: dict[str, object] = {}
        for c in eng.clusters.values():
            seen.update(c.edges)
        for r in seen.values():
            dt = eng.events[r.b].ts - eng.events[r.a].ts
            stats["edges"] += 1
            if dt < 0:
                ev = dict(r.evidence)
                stats[f"negative:{r.rule}"] += 1
                stats["negative" + (":order_uncertain" if ev.get("order_uncertain") else ":UNMARKED")] += 1
                skew = eng._skew(eng.events[r.a].event, eng.events[r.b].event)
                if -dt > skew + 1e-6:
                    stats["negative:BEYOND_SKEW"] += 1
                worst[r.rule] = min(worst.get(r.rule, 0.0), dt)
    print(json.dumps({"split": a.split, "dataset": ds.DATASET_VERSION, "counts": dict(sorted(stats.items())),
                      "most_negative_dt_s": {k: round(v, 3) for k, v in sorted(worst.items())}}, indent=1))
    bad = stats["negative:UNMARKED"] + stats["negative:BEYOND_SKEW"] + sum(
        v for k, v in stats.items() if k.split(":")[-1] in ("shared_resource", "shared_endpoint", "credential_reuse",
                                                            "colocated_novel_activity", "sequence_similarity",
                                                            "process_lineage"))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
