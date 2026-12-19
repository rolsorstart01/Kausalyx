"""Profile the live ingest path (Service.ingest): pipeline vs persistence vs publication, per event.

Uses a real SQLite file in a temporary directory and replays one kxeval dev stream through
Service.ingest in collector-sized batches, the way POST /api/ingest delivers them. Simulated
events skip signature checks; everything else is the production code path.

  cd benchmark; python tools/profile_live_path.py [--run dev-0001] [--batch 50] [--events 3000]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "benchmark"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="dev-0001")
    ap.add_argument("--batch", type=int, default=50)
    ap.add_argument("--events", type=int, default=3000)
    a = ap.parse_args()
    from kxeval import datasets as ds
    stream = ds.load_stream("dev", a.run)
    tmp = tempfile.mkdtemp()
    os.environ.update(KX_DB_PATH=f"{tmp}/kx.db", KX_JWT_SECRET="x" * 40, KX_MODE="secure")
    from kausalyx import service as svc_mod
    from kausalyx.config import Settings
    s = svc_mod.Service(Settings())
    spans = {"pipeline": 0.0, "persist": 0.0, "publish": 0.0}
    orig_ingest, orig_exec, orig_pub = s.pipeline.ingest_raw, s.db.execute, s.hub.publish

    def timed(name, fn):
        def w(*x, **k):
            t = time.perf_counter()
            try:
                return fn(*x, **k)
            finally:
                spans[name] += time.perf_counter() - t
        return w
    s.pipeline.ingest_raw = timed("pipeline", orig_ingest)
    s.db.execute = timed("persist", orig_exec)
    s.hub.publish = timed("publish", orig_pub)
    q = s.hub.subscribe()  # one live dashboard
    rows = [r for _, r in stream["deliveries"]][: a.events]
    per_batch = []
    t_all = time.perf_counter()
    for i in range(0, len(rows), a.batch):
        t = time.perf_counter()
        s.ingest(rows[i:i + a.batch], simulated=True)
        per_batch.append(time.perf_counter() - t)
        while not q.empty():
            q.get_nowait()
    total = time.perf_counter() - t_all
    n = len(rows)
    out = {"events": n, "batch": a.batch, "total_s": round(total, 3), "us_per_event": round(1e6 * total / n, 1),
           "us_per_event_by_stage": {k: round(1e6 * v / n, 1) for k, v in spans.items()},
           "batch_ms_median": round(1000 * statistics.median(per_batch), 2),
           "batch_ms_max": round(1000 * max(per_batch), 2),
           "worst_case_wait_for_last_event_in_batch_ms": round(1000 * max(per_batch), 2)}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
