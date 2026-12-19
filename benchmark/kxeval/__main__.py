"""kxeval command line. Run from the benchmark/ directory.

  python -m kxeval [--dataset kxeval-4|kxeval-3] COMMAND ...   (default kxeval-4)

  python -m kxeval describe                         # list scenario families, splits, conditions
  python -m kxeval generate dev|val|test|all        # write datasets to benchmark/data/kxeval-3 (+ manifests)
  python -m kxeval verify [dev|val|test|all]        # regenerate and compare with the committed manifests
  python -m kxeval detect dev [--detector frozen]   # run a detector -> results/*.predictions.json
  python -m kxeval detect test --final --note "..." # held-out: refused without --final; recorded in the ledger
  python -m kxeval score <predictions.json>         # -> <name>.metrics.json and <name>.md
  python -m kxeval compare A.metrics.json B.metrics.json
  python -m kxeval repro A.predictions.json B.predictions.json   # identical apart from wall-clock timing?
  python -m kxeval bench dev                        # detect + score in one go
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import datasets as ds
from . import report
from . import score as scoring


def _splits(arg: str) -> list[str]:
    return list(ds.SPLITS) if arg == "all" else [arg]


def cmd_score(pred_path: Path) -> Path:
    pred = json.loads(pred_path.read_text())
    ds.use(pred.get("dataset", {}).get("dataset_version", ds.DATASET_VERSION))
    truths = {rid: ds.load_truth(pred["split"], rid) for rid in pred["runs"]}
    m = scoring.score(pred, truths)
    base = str(pred_path).removesuffix(".predictions.json")
    Path(base + ".metrics.json").write_text(json.dumps(m, indent=1))
    Path(base + ".md").write_text(report.render(m))
    u = m["summary"]["units"]
    lat = m["summary"]["latency"]["latency_s"]
    print(f"{pred['split']} {pred['detector']} {pred['detector_hash']}: recall {u['recall']} ({u['tp']}/{u['positives']}) "
          f"precision {u['precision']} F1 {u['f1']} FPR {u['fpr']} ({u['fp']}/{u['negatives']}) "
          f"latency median/p90/p95 {lat['median']}/{lat['p90']}/{lat['p95']} s")
    return Path(base + ".metrics.json")


def strip_timing(p: dict) -> dict:
    return {rid: {k: v for k, v in r.items() if k != "timing"} for rid, r in p["runs"].items()}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="kxeval", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default=None, choices=list(ds.VERSIONS),
                    help=f"dataset version (default {ds.DEFAULT_VERSION}, or KXEVAL_DATASET)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("describe")
    g = sub.add_parser("generate"); g.add_argument("split", choices=[*ds.SPLITS, "all"]); g.add_argument("--limit", type=int)
    v = sub.add_parser("verify"); v.add_argument("split", nargs="?", default="all", choices=[*ds.SPLITS, "all"])
    for name in ("detect", "bench"):
        d = sub.add_parser(name)
        d.add_argument("split", choices=list(ds.SPLITS))
        d.add_argument("--detector", default="current", choices=["current", "frozen"])
        d.add_argument("--detector-dir", type=Path, help="directory containing a kausalyx/ package to evaluate instead")
        d.add_argument("--detector-name", default="custom", help="label used with --detector-dir")
        d.add_argument("--limit", type=int)
        d.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                       help="engine config override (val split only, for threshold selection)")
        d.add_argument("--note", default="")
        d.add_argument("--final", action="store_true", help="required for the held-out test split")
        d.add_argument("--rerun-reason")
        d.add_argument("--out", type=Path)
        d.add_argument("--quiet", action="store_true")
    s = sub.add_parser("score"); s.add_argument("predictions", type=Path)
    c = sub.add_parser("compare"); c.add_argument("a", type=Path); c.add_argument("b", type=Path)
    c.add_argument("--labels", nargs=2, default=["before", "after"])
    r = sub.add_parser("repro"); r.add_argument("a", type=Path); r.add_argument("b", type=Path)
    a = ap.parse_args(argv)
    if a.dataset:
        ds.use(a.dataset)
    ev, sc = ds.ev, ds.sc

    if a.cmd == "describe":
        print(json.dumps({"scenario_set_version": sc.SCENARIO_SET_VERSION, "scenario_set_hash": sc.scenario_set_hash(),
                          "generator_version": ev.GENERATOR_VERSION, "families": sc.describe(),
                          "conditions": ev.CONDITIONS, "condition_groups": ev.CONDITION_GROUP, "splits": ds.SPLITS}, indent=1))
    elif a.cmd == "generate":
        for split in _splits(a.split):
            m = ds.generate(split, a.limit)
            print(f"{split}: {m['runs']} runs, split digest {m['split_digest'][:16]}, instances {m['instances_by_kind']}")
    elif a.cmd == "verify":
        problems = []
        for split in _splits(a.split):
            problems += ds.verify(split)
        problems += ds.cross_split_overlap()
        print("\n".join(problems) or "OK: manifests match a fresh regeneration; no stream repeats across splits")
        sys.exit(1 if problems else 0)
    elif a.cmd in ("detect", "bench"):
        from . import detect  # imported here so the other commands never load the detector
        overrides = {}
        for kv in a.set:
            k, _, val = kv.partition("=")
            overrides[k] = float(val) if k != "min_progression" else int(val)
        if overrides and a.split == "test":
            raise SystemExit("engine overrides are not allowed on the held-out test split")
        which = detect.register_detector_dir(a.detector_dir, a.detector_name) if a.detector_dir else a.detector
        out = detect.run_split(a.split, which, a.out, a.limit, overrides, a.note, a.final, a.rerun_reason, a.quiet)
        print(f"predictions: {out}")
        if a.cmd == "bench":
            cmd_score(out)
    elif a.cmd == "score":
        cmd_score(a.predictions)
    elif a.cmd == "compare":
        print(report.compare(json.loads(a.a.read_text()), json.loads(a.b.read_text()), *a.labels))
    elif a.cmd == "repro":
        x, y = json.loads(a.a.read_text()), json.loads(a.b.read_text())
        same = strip_timing(x) == strip_timing(y)
        diff = [rid for rid in x["runs"] if strip_timing(x).get(rid) != strip_timing(y).get(rid)]
        print("IDENTICAL (ignoring wall-clock timing)" if same else f"DIFFERENT in {len(diff)} runs, e.g. {diff[:5]}")
        sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
