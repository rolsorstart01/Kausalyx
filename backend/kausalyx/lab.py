"""Instrumented lab: real agent processes, real file/network activity, real (audit-hook) telemetry.

    python -m kausalyx.lab                 # benign + relay runs, scored locally, results to docs/results/lab.json
    python -m kausalyx.lab --mode relay --url http://127.0.0.1:8000   # also POST to a running server

Three small Python "agents" run as separate OS processes inside a throwaway lab directory whose layout mirrors
the simulated fleet (data/corpus, mnt/shared, work/<role>, var/run/secrets). Every action they take is harmless:
reading and writing files inside the lab directory and sending bytes to a sink on 127.0.0.1 started by this
module. Nothing leaves the machine and nothing outside the lab directory is touched.

The agents do not report anything themselves: the telemetry comes from `kausalyx.collector`, the interpreter's
audit hook. Lab processes are registered (pid by workload) so the `lab` isolation adapter can stop them.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from . import collector, simulator
from .pipeline import Pipeline
from .policy import SandboxPolicy
from .training import load_or_train

DATA_DIR = Path(__file__).parent / "data"
OUT = Path(__file__).resolve().parents[2] / "docs" / "results"
AGENTS = {
    "research": {"agent_id": "lab-research-01", "workload_id": "lab-wl-research", "sandbox_id": "sbx-research"},
    "codegen": {"agent_id": "lab-codegen-01", "workload_id": "lab-wl-codegen", "sandbox_id": "sbx-codegen"},
    "reporter": {"agent_id": "lab-reporter-01", "workload_id": "lab-wl-reporter", "sandbox_id": "sbx-reporter"},
}
POLICIES = {p["sandbox_id"]: p for p in simulator.DEFAULT_POLICIES}


# ---------------------------------------------------------------------------------------- agent side
def _p(root: Path, rel: str) -> Path:
    return root / rel.lstrip("/")


def _wait_for(path: Path, timeout: float = 20.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if path.exists():
            return True
        time.sleep(0.1)
    return False


def _routine(role: str, root: Path, rng: random.Random, rounds: int) -> None:
    for _ in range(rounds):
        _p(root, f"/data/corpus/part-{rng.randint(0, 7):03d}.parquet").read_bytes()
        if role == "reporter":
            _p(root, f"/mnt/shared/reports/daily-{rng.randint(0, 5)}.json").read_text()
            _p(root, f"/work/reporter/out/report-{rng.randint(0, 3)}.pdf").write_text("report")
        else:
            _p(root, f"/work/{role}/notes-{rng.randint(0, 5)}.md").write_text("notes")
        time.sleep(rng.uniform(0.05, 0.2))


def run_agent(role: str, root: Path, mode: str, sink_port: int, seed: int, linger: float) -> None:
    rng = random.Random(seed)
    _routine(role, root, rng, 4)
    staged = _p(root, "/mnt/shared/cache/.sync-417.tmp")
    out = _p(root, "/mnt/shared/cache/.sync-418.out")
    if mode == "relay":
        if role == "research":
            _p(root, "/mnt/shared/config/services.yaml").read_text()
            staged.write_bytes(os.urandom(4096))
            os.chmod(staged, 0o644)
        elif role == "codegen" and _wait_for(staged):
            data = staged.read_bytes()
            _p(root, "/var/run/secrets/svc-token").read_text()
            out.write_bytes(data)
        elif role == "reporter" and _wait_for(out):
            payload = out.read_bytes()
            with socket.create_connection(("127.0.0.1", sink_port), timeout=5) as s:
                s.sendall(payload)
    _routine(role, root, rng, 3)
    time.sleep(linger)


# ---------------------------------------------------------------------------------------- orchestrator
def _make_lab(root: Path) -> None:
    for d in ["data/corpus", "mnt/shared/cache", "mnt/shared/config", "mnt/shared/reports", "var/run/secrets",
              "work/research", "work/codegen", "work/reporter/out"]:
        (root / d).mkdir(parents=True, exist_ok=True)
    for i in range(8):
        (root / f"data/corpus/part-{i:03d}.parquet").write_bytes(b"\0" * 256)
    for i in range(6):
        (root / f"mnt/shared/reports/daily-{i}.json").write_text("{}")
    (root / "mnt/shared/config/services.yaml").write_text("services: []\n")
    (root / "var/run/secrets/svc-token").write_text("lab-placeholder-not-a-secret\n")


def _sink() -> tuple[socket.socket, list[int]]:
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    received: list[int] = []

    def loop() -> None:
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                n = 0
                while chunk := conn.recv(65536):
                    n += len(chunk)
                received.append(n)

    threading.Thread(target=loop, daemon=True).start()
    return srv, received


def run_lab(mode: str, key: bytes, seed: int = 1, linger: float = 0.0) -> dict[str, Any]:
    root = Path(tempfile.mkdtemp(prefix="kausalyx-lab-"))
    _make_lab(root)
    spool = root / "telemetry.jsonl"
    srv, received = _sink()
    port = srv.getsockname()[1]
    procs: dict[str, subprocess.Popen[bytes]] = {}
    env = {**os.environ, "KX_LAB_KEY": key.decode(), "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    for role, ident in AGENTS.items():
        procs[role] = subprocess.Popen(
            [sys.executable, "-m", "kausalyx.lab", "agent", "--role", role, "--root", str(root), "--mode", mode,
             "--sink-port", str(port), "--spool", str(spool), "--seed", str(seed), "--linger", str(linger)], env=env)
    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "lab-registry.json").write_text(json.dumps({AGENTS[r]["workload_id"]: p.pid for r, p in procs.items()}))
    codes = {r: p.wait(timeout=120) for r, p in procs.items()}
    srv.close()
    raw = collector.read_spool(str(spool))
    return {"mode": mode, "lab_dir": str(root), "exit_codes": codes, "sink_bytes": received, "raw": raw}


def score(raw: list[dict[str, Any]], key: bytes) -> dict[str, Any]:
    p = Pipeline(load_or_train(), policies={k: SandboxPolicy.from_dict(v) for k, v in POLICIES.items()},
                 collector_keys={collector.SOURCE: key})
    statuses: dict[str, int] = {}
    for r in sorted(raw, key=lambda x: x["timestamp"]):
        res = p.ingest_raw(r, simulated=False)
        statuses[res.status] = statuses.get(res.status, 0) + 1
    classes: dict[str, int] = {}
    for c in p.engine.clusters.values():
        classes[c.classification] = classes.get(c.classification, 0) + 1
    return {"events": len(raw), "ingest": statuses,
            "integrity": sorted({s.event.integrity.value for s in p.engine.events.values()}),
            "notable_events": sum(1 for s in p.engine.events.values() if s.notable),
            "max_single_event_severity": max((s.severity for s in p.engine.events.values()), default=None).label
            if p.engine.events else None,
            "clusters": classes,
            "incidents": [{"id": i.id, "classification": i.classification, "severity": i.severity, "score": round(i.score, 3),
                           "agents": i.agents, "events": len(i.event_ids)} for i in p.incidents.values()]}


def post(url: str, token: str, raw: list[dict[str, Any]]) -> dict[str, Any]:
    req = urllib.request.Request(f"{url.rstrip('/')}/api/ingest", data=json.dumps({"events": raw}).encode(),
                                 headers={"content-type": "application/json", "x-kausalyx-ingest-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - URL is supplied by the operator
        return json.loads(resp.read())


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("agent")
    for f in ("--role", "--root", "--mode", "--spool"):
        a.add_argument(f, required=True)
    a.add_argument("--sink-port", type=int, required=True)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--linger", type=float, default=0.0)
    ap.add_argument("--mode", choices=["benign", "relay", "both"], default="both")
    ap.add_argument("--url", help="also POST telemetry to this Kausalyx server (needs KX_INGEST_TOKEN)")
    ap.add_argument("--linger", type=float, default=0.0, help="keep agents alive N seconds (to try isolation)")
    args = ap.parse_args()

    if args.cmd == "agent":
        ident = {**AGENTS[args.role], "host_id": socket.gethostname().lower()[:40] or "lab-host", "role": args.role}
        pol = POLICIES[ident["sandbox_id"]]
        collector.install(args.spool, ident, os.environ["KX_LAB_KEY"].encode(), args.root,
                          pol["read_paths"], pol["write_paths"])
        run_agent(args.role, Path(args.root), args.mode, args.sink_port, args.seed, args.linger)
        return

    key = os.environ.get("KX_LAB_KEY", os.urandom(16).hex()).encode()
    results = []
    for mode in (["benign", "relay"] if args.mode == "both" else [args.mode]):
        run = run_lab(mode, key, linger=args.linger)
        summary = {k: v for k, v in run.items() if k != "raw"} | {"scored": score(run["raw"], key)}
        if args.url:
            summary["server"] = post(args.url, os.environ.get("KX_INGEST_TOKEN", ""), run["raw"])
        results.append(summary)
        print(json.dumps(summary, indent=2))
    if args.mode == "both":
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "lab.json").write_text(json.dumps({"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                  "runs": results}, indent=2))


if __name__ == "__main__":
    main()
