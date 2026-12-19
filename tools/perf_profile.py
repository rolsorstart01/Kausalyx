"""Kausalyx performance profile with separated latency components.

    python tools/perf_profile.py [--events 2000] [--out profile.json]

Starts its own server (uvicorn, temporary SQLite database, secure mode, unsigned events accepted) on a free
local port, feeds it a simulated workload (kausalyx.simulator: six background agents plus one coordinated
relay scenario), and measures separately:

  engine      per-event processing inside the pipeline, by stage (normalise, anomaly, correlation, incident
              tracking), measured in-process on the same events with the engine's own timers
  ingest_http client-observed round trip of POST /api/ingest, one event per request and 50 per request
              (includes JSON parsing, auth, the SQLite transaction and the engine)
  live        POST sent -> the matching {"type":"event"} message received on an authenticated WebSocket
  read_api    GET latency of the views an analyst opens (incident list, reconstruction, graph, events page)

All data is synthetic and local. Numbers describe this machine and this workload only; they are not a
capacity claim. Uses only the project's own dependencies (uvicorn[standard] provides `websockets`).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summary(ms: list[float]) -> dict[str, float]:
    return {"n": len(ms), "p50_ms": round(pct(ms, 50), 3), "p95_ms": round(pct(ms, 95), 3),
            "p99_ms": round(pct(ms, 99), 3), "max_ms": round(max(ms), 3) if ms else float("nan"),
            "mean_ms": round(statistics.fmean(ms), 3) if ms else float("nan")}


def workload(n: int) -> list[dict]:
    from kausalyx import simulator
    # timestamps end "now", so the server's age limit and clock-skew checks treat them as fresh
    duration = 7200.0
    t0 = datetime.now(timezone.utc) - timedelta(seconds=duration + 60)
    raws: list[dict] = []
    seed = 0
    while len(raws) < n:
        run = simulator.build("coordinated_relay_file", seed=seed, duration=duration, t0=t0)
        raws += run.raw
        seed += 1
    raws = sorted(raws[:n], key=lambda r: r["timestamp"])
    for i, r in enumerate(raws):
        r["event_id"] = f"perf-{i:06d}"
        r.pop("signature", None)
    return raws


def engine_profile(raws: list[dict]) -> dict:
    from kausalyx.pipeline import Pipeline
    from kausalyx.training import load_or_train
    pipe = Pipeline(load_or_train())
    pipe.timings = {}
    per: list[float] = []
    for r in raws:
        t = time.perf_counter()
        pipe.ingest_raw(dict(r), "native", False)
        per.append(1000 * (time.perf_counter() - t))
    stages = {k: round(1000 * v / len(raws), 4) for k, v in sorted(pipe.timings.items())}
    return {"per_event": summary(per), "stage_mean_ms_per_event": stages,
            "incidents": len(pipe.incidents)}


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def req(base: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[float, dict | list]:
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(base + path, data=data, method="POST" if body is not None else "GET",
                               headers={"content-type": "application/json", **(headers or {})})
    t = time.perf_counter()
    with urllib.request.urlopen(r, timeout=30) as resp:
        out = json.loads(resp.read())
    return 1000 * (time.perf_counter() - t), out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", type=int, default=2000)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    raws = workload(a.events)
    result: dict = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "machine": {"python": platform.python_version(), "platform": platform.platform(),
                                "cpus": os.cpu_count()},
                    "workload": {"events": len(raws), "generator": "kausalyx.simulator coordinated_relay_file + background",
                                 "synthetic": True}}
    result["engine"] = engine_profile([dict(r) for r in raws])

    tmp = tempfile.mkdtemp(prefix="kxperf-")
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "KX_DB_PATH": f"{tmp}/kx.db", "KX_ADMIN_PASSWORD": "perf-admin-password-1",
           "KX_JWT_SECRET": os.urandom(24).hex(), "KX_INGEST_TOKEN": "perf-ingest-token-123456",
           "KX_INGEST_RATE_PER_MIN": "1000000", "KX_REQUIRE_SIGNATURES": "0"}
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "kausalyx.api:create_app", "--factory",
                            "--port", str(port), "--log-level", "warning"], cwd=ROOT / "backend", env=env)
    try:
        for _ in range(100):
            try:
                req(base, "/api/health")
                break
            except OSError:
                time.sleep(0.1)
        _, login = req(base, "/api/auth/login", {"username": "admin", "password": "perf-admin-password-1"})
        token = login["token"]
        auth = {"authorization": f"Bearer {token}"}
        ingest_h = {"x-kausalyx-ingest-token": "perf-ingest-token-123456"}

        sent: dict[str, float] = {}
        received: dict[str, float] = {}
        ready = threading.Event()
        stop = threading.Event()

        async def listen() -> None:
            import websockets
            async with websockets.connect(f"ws://127.0.0.1:{port}/api/ws", max_size=None) as ws:
                await ws.send(json.dumps({"token": token}))
                ready.set()
                while not stop.is_set():
                    try:
                        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=0.5))
                    except asyncio.TimeoutError:
                        continue
                    if msg.get("type") == "event":
                        received.setdefault(msg["event"]["event_id"], time.perf_counter())

        th = threading.Thread(target=lambda: asyncio.run(listen()), daemon=True)
        th.start()
        ready.wait(10)
        time.sleep(0.3)

        half = len(raws) // 2
        single: list[float] = []
        for r in raws[:half]:
            sent[r["event_id"]] = time.perf_counter()
            ms, _ = req(base, "/api/ingest", {"events": [r]}, ingest_h)
            single.append(ms)
        batch: list[float] = []
        t_batch = time.perf_counter()
        for i in range(half, len(raws), 50):
            chunk = raws[i:i + 50]
            now = time.perf_counter()
            for r in chunk:
                sent[r["event_id"]] = now
            ms, _ = req(base, "/api/ingest", {"events": chunk}, ingest_h)
            batch.append(ms)
        batch_wall = time.perf_counter() - t_batch
        time.sleep(1.0)
        stop.set()
        th.join(5)
        live = [1000 * (received[e] - sent[e]) for e in sent if e in received and e.startswith("perf-")]
        live_single = [1000 * (received[r["event_id"]] - sent[r["event_id"]]) for r in raws[:half]
                       if r["event_id"] in received]
        result["ingest_http"] = {"one_event_per_request": summary(single),
                                 "fifty_events_per_request": summary(batch),
                                 "batched_throughput_events_per_s": round((len(raws) - half) / batch_wall, 1)}
        result["live"] = {"post_to_ws_one_event_per_request": summary(live_single),
                          "post_to_ws_all": summary(live),
                          "events_sent": len(sent), "events_received_on_ws": len([e for e in sent if e in received])}

        _, incs = req(base, "/api/incidents", headers=auth)
        reads: dict[str, list[float]] = {"incidents": [], "reconstruction": [], "graph": [], "events_page": []}
        for _ in range(20):
            reads["incidents"].append(req(base, "/api/incidents", headers=auth)[0])
            reads["events_page"].append(req(base, "/api/events?limit=200", headers=auth)[0])
            if incs:
                iid = incs[0]["id"]
                reads["reconstruction"].append(req(base, f"/api/incidents/{iid}", headers=auth)[0])
                reads["graph"].append(req(base, f"/api/incidents/{iid}/graph", headers=auth)[0])
        result["read_api"] = {k: summary(v) for k, v in reads.items() if v}
        result["read_api"]["incidents_in_store"] = len(incs)
    finally:
        t = time.perf_counter()
        srv.terminate()
        try:
            srv.wait(15)
            result["server_shutdown_s"] = round(time.perf_counter() - t, 2)
        except subprocess.TimeoutExpired:
            srv.kill()
            result["server_shutdown_s"] = "did not stop within 15 s of SIGTERM; killed"
            print("warning: server did not stop within 15 s of SIGTERM", file=sys.stderr)
    text = json.dumps(result, indent=1)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
