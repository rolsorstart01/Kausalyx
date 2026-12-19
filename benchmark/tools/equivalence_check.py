"""Event-by-event equivalence of two detector builds (used to show a performance change is output-identical).

For every delivered event it records the state of the cluster the event landed in (classification,
score, breakdown, stages, impact indicators, chain status, unobserved list, notes, agents, size) and
the incidents created or changed, then hashes the sequence per run. Run once per build and compare.

  python tools/equivalence_check.py --detector-dir /path/to/old/backend --out old.json [--baseline shipped|fleet]
  python tools/equivalence_check.py --detector-dir ../backend --out new.json
  python tools/equivalence_check.py --compare old.json new.json

--baseline shipped uses the shipped simulator baseline instead of fitting one per fleet; on kxeval
fleets that makes clusters very large, which is the stress case for rescoring.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--detector-dir", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--split", default="dev")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--baseline", default="fleet", choices=["fleet", "shipped"])
    ap.add_argument("--compare", nargs=2, type=Path)
    a = ap.parse_args()
    if a.compare:
        x, y = (json.loads(p.read_text()) for p in a.compare)
        diff = [r for r in x["runs"] if x["runs"][r] != y["runs"].get(r)]
        print(f"{len(x['runs'])} runs compared; {len(diff)} differ" + (f": {diff[:10]}" if diff else " (identical, event by event)"))
        sys.exit(1 if diff else 0)
    from kxeval import datasets as ds
    from kxeval import detect
    which = detect.register_detector_dir(a.detector_dir, "eq")
    d = detect.Detector(which)
    out = {}
    for rid in ds.run_ids(a.split)[: a.limit]:
        st = ds.load_stream(a.split, rid)
        base = d.shipped if a.baseline == "shipped" else d.fleet_baseline(st["warmup"])
        pipe = d.pipeline.Pipeline(base, d.correlation.EngineConfig(),
                                   {p["sandbox_id"]: d.policy.SandboxPolicy.from_dict(p) for p in st["policies"]},
                                   allow_replay=True)
        h = hashlib.sha256()
        for _, raw in st["deliveries"]:
            res = pipe.ingest_raw(raw, simulated=True)
            c = pipe.engine.cluster_of(raw.get("event_id", ""))
            state = None if c is None else [c.classification, c.score, c.breakdown, c.stages, c.impact, c.chain_status,
                                            c.unobserved, c.notes, c.agents, len(c.events), len(c.edges),
                                            c.crossed_at_event_ts]
            inc = [[i.id, i.classification, i.score, i.severity, len(i.event_ids)] for i in res.incidents_changed]
            h.update(json.dumps([res.status, state, inc, res.incidents_created], sort_keys=True, default=str).encode())
        out[rid] = h.hexdigest()
    a.out.write_text(json.dumps({"detector_hash": detect.detector_hash(which), "baseline": a.baseline, "runs": out}))
    print(f"wrote {len(out)} run digests to {a.out}")


if __name__ == "__main__":
    main()
