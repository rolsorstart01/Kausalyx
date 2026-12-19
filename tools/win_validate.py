"""Native collector validation run (written for the v1 Windows check; also runs on Linux).

Starts a secure-mode Kausalyx server and the hostwatch collector as the CURRENT user, drives a small test agent,
interrupts the server, stops the collector, and records what actually arrived. Nothing here needs administrator
rights; the script records whether it was run with them.

    cd <repo>
    python tools/win_validate.py            # prints the path of report.json and report.md when done

Everything runs on 127.0.0.1 and in a fresh temporary folder. No real agent, network or third-party system is
touched. The server is stopped at the end; the temporary folder is kept so the logs can be read.
"""

from __future__ import annotations

import json
import os
import platform
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PORT, LISTEN_PORT = 8877, 8878
WIN = sys.platform == "win32"
PY = sys.executable

AGENT = r'''
import socket, subprocess, sys, time
from pathlib import Path
work, phase, port = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
f = work / f"{phase}-created.txt"
f.write_text("kxval " + phase)
held = work / f"{phase}-held.txt"
held.write_text("read me")
with open(held, "r") as h:                       # held open across polls -> file_open / file_read
    s = socket.create_connection(("127.0.0.1", port))   # held open across polls -> net_connect
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])  # process_start / exit
    time.sleep(4)
    s.close()
    child.wait()
f.unlink()                                        # file_delete
time.sleep(2)
'''


def now() -> float:
    return round(time.time(), 3)


class Run:
    def __init__(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="kxval-"))
        self.work = self.dir / "kxval" / "work"   # the agent name in the path attributes file events to it
        self.work.mkdir(parents=True)
        self.agent_py = self.dir / "kxval_agent.py"
        self.agent_py.write_text(AGENT)
        self.key, self.token = secrets.token_hex(16), secrets.token_hex(16)
        self.admin_pw = secrets.token_hex(12)
        self.url = f"http://127.0.0.1:{PORT}"
        self.report: dict = {"started": now(), "checks": {}, "notes": []}
        self.server: subprocess.Popen | None = None
        self.samples: list[dict] = []

    # ------------------------------------------------------------------ helpers
    def env(self, **extra: str) -> dict:
        e = {k: v for k, v in os.environ.items() if not k.startswith("KX_")}
        e.update(extra)
        return e

    def check(self, name: str, ok: bool, detail) -> None:
        self.report["checks"][name] = {"ok": bool(ok), "detail": detail}
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)

    def http(self, path: str, token: str | None = None, body: dict | None = None):
        req = urllib.request.Request(self.url + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"content-type": "application/json",
                                              **({"authorization": f"Bearer {token}"} if token else {})})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    # ------------------------------------------------------------------ server
    def start_server(self) -> None:
        log = open(self.dir / "server.log", "ab")
        self.server = subprocess.Popen(
            [PY, "-m", "uvicorn", "--factory", "kausalyx.api:create_app", "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=BACKEND, stdout=log, stderr=subprocess.STDOUT,
            env=self.env(KX_MODE="secure", KX_JWT_SECRET=secrets.token_hex(32), KX_DB_PATH=str(self.dir / "kx.db"),
                         KX_INGEST_TOKEN=self.token, KX_COLLECTOR_KEYS=f"hostwatch={self.key}",
                         KX_ADMIN_PASSWORD=self.admin_pw, KX_STATIC_DIR=str(self.dir / "no-ui")))
        for _ in range(60):
            try:
                self.http("/api/health")
                return
            except OSError:
                time.sleep(0.5)
        raise SystemExit("server did not start; see " + str(self.dir / "server.log"))

    def stop_server(self) -> None:
        if self.server and self.server.poll() is None:
            self.server.terminate()
            self.server.wait(timeout=20)

    # ------------------------------------------------------------------ steps
    def identity(self) -> None:
        info = {"platform": platform.platform(), "python": sys.version.split()[0], "user": psutil.Process().username()}
        if WIN:
            import ctypes
            info["elevated"] = bool(ctypes.windll.shell32.IsUserAnAdmin())
            groups = subprocess.run(["whoami", "/groups", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
            admin_rows = [r for r in groups.splitlines() if "S-1-5-32-544" in r]
            info["administrators_group"] = ("not a member" if not admin_rows else
                                            "member, deny-only (UAC-filtered token)" if "deny only" in admin_rows[0].lower()
                                            else "member, enabled")
            info["integrity_level"] = next((r.split(",")[0].strip('"') for r in groups.splitlines()
                                            if "Mandatory Label" in r), "unknown")
        else:
            info["elevated"] = os.geteuid() == 0
        self.report["identity"] = info
        print("identity:", info, flush=True)
        self.check("runs_without_administrator_rights", not info["elevated"], info)

    def start_listener(self) -> None:
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", LISTEN_PORT))
        srv.listen(8)

        def loop() -> None:
            while True:
                try:
                    c, _ = srv.accept()
                    threading.Thread(target=lambda: (c.recv(1), c.close()), daemon=True).start()
                except OSError:
                    return
        threading.Thread(target=loop, daemon=True).start()

    def start_collector(self) -> subprocess.Popen:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if WIN else 0
        p = subprocess.Popen([PY, "-m", "kausalyx.hostwatch", "--url", self.url, "--agent", "kxval=kxval_agent.py",
                              "--watch", str(self.work), "--interval", "1"],
                             cwd=BACKEND, stdout=open(self.dir / "hostwatch.out", "ab"),
                             stderr=open(self.dir / "hostwatch.err", "ab"), creationflags=flags,
                             env=self.env(KX_HOSTWATCH_KEY=self.key, KX_INGEST_TOKEN=self.token))
        threading.Thread(target=self.sample, args=(p.pid,), daemon=True).start()
        return p

    def sample(self, pid: int) -> None:
        try:
            proc = psutil.Process(pid)
            # a Windows venv python.exe is a small launcher that runs the real interpreter as a child; measure that
            time.sleep(1.5)
            kids = [c for c in proc.children(recursive=True) if "python" in c.name().lower()]
            if kids:
                proc = kids[-1]
            self.report["measured_process"] = {"pid": proc.pid, "name": proc.name(), "launcher_pid": pid,
                                               "via_launcher": bool(kids)}
            proc.cpu_percent(None)
            while True:
                time.sleep(1)
                with proc.oneshot():
                    self.samples.append({"cpu_percent": proc.cpu_percent(None), "rss_mb": proc.memory_info().rss / 2**20,
                                         "threads": proc.num_threads()})
        except psutil.Error:
            return

    def agent(self, phase: str) -> None:
        subprocess.run([PY, str(self.agent_py), str(self.work), phase, str(LISTEN_PORT)], check=True, timeout=60)

    def events(self, token: str) -> list[dict]:
        return self.http("/api/events?limit=1000", token)

    def stop_collector(self, p: subprocess.Popen) -> dict:
        t0 = time.time()
        if WIN:
            p.send_signal(signal.CTRL_BREAK_EVENT)   # what a console stop / service wrapper sends to a process group
            how = "CTRL_BREAK_EVENT"
        else:
            p.send_signal(signal.SIGTERM)
            how = "SIGTERM"
        try:
            code = p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()
            code = "killed after 20 s"
        return {"signal": how, "exit_code": code, "seconds": round(time.time() - t0, 2)}

    def permission_probe(self) -> None:
        """Can this user inspect another user's / a system process? What does hostwatch do when it cannot?"""
        denied, tried = [], 0
        me = psutil.Process().username()
        mine = {a.pid for a in psutil.Process().parents()}  # hostwatch never reports its own ancestors (e.g. init)
        names_mine = set()
        for a in psutil.Process().parents():
            try:
                names_mine.add(a.name())
            except psutil.Error:
                pass
        for p in psutil.process_iter(["name", "username"]):
            if p.pid in mine or p.info["name"] in names_mine:
                continue
            # a process whose owner cannot even be read (username None) is exactly the kind this probe wants
            if p.pid in (0, 4) or p.info["username"] == me or tried >= 25:
                continue
            tried += 1
            row = {"name": p.info["name"]}
            for what, fn in (("open_files", p.open_files), ("net_connections", lambda: p.net_connections("inet")),
                             ("cmdline", p.cmdline)):
                try:
                    fn()
                    row[what] = "allowed"
                except psutil.AccessDenied:
                    row[what] = "denied"
                except psutil.Error as exc:
                    row[what] = type(exc).__name__
            denied.append(row)
        self.report["permission_probe"] = denied
        n = sum(1 for r in denied if "denied" in r.values())
        # a check that found nothing to test is NOT a pass
        self.check("permission_refusals_found_to_test", n > 0,
                   f"{n} of {len(denied)} other-user/system processes refused at least one inspection")
        # hostwatch pointed at a process it cannot fully inspect: does it run, and does it say so?
        target = next((r["name"] for r in denied
                       if (r.get("open_files") == "denied" or r.get("net_connections") == "denied") and r["name"]), None)
        if not target:
            self.report["notes"].append("no other-user process found to point hostwatch at")
            self.check("permission_failures_reported_by_hostwatch", False, "NOT TESTED: no refused process found")
            return
        out = subprocess.run([PY, "-m", "kausalyx.hostwatch", "--agent", f"probe={target}", "--duration", "20",
                              "--interval", "1"], cwd=BACKEND, capture_output=True, text=True, timeout=90,
                             env=self.env())
        lines = [json.loads(x) for x in out.stdout.splitlines() if x.startswith("{")]
        beats = [e for e in lines if e["event_type"] == "collector_heartbeat"]
        self.report["permission_hostwatch"] = {
            "target": target, "exit_code": out.returncode, "events": len(lines),
            "types": sorted({e["event_type"] for e in lines}),
            "last_heartbeat_counters": beats[-1]["metadata"].get("counters") if beats else None,
            "stderr_tail": out.stderr[-400:]}
        self.check("hostwatch_survives_unpermitted_process", out.returncode == 0, self.report["permission_hostwatch"])
        counters = self.report["permission_hostwatch"]["last_heartbeat_counters"] or {}
        self.check("permission_failures_reported_by_hostwatch", (counters.get("denied") or 0) > 0,
                   {"target": target, "counters": counters})

    # ------------------------------------------------------------------ main
    def main(self) -> None:
        self.identity()
        self.start_listener()
        self.start_server()
        tok = self.http("/api/auth/login", body={"username": "admin", "password": self.admin_pw})["token"]
        t_start = time.time()
        hw = self.start_collector()
        time.sleep(4)
        self.check("collector_started", hw.poll() is None, {"pid": hw.pid, "startup_s": round(time.time() - t_start, 1)})

        # phase A: normal delivery
        self.agent("phaseA")
        time.sleep(6)
        ev = [e for e in self.events(tok) if e["agent_id"] == "kxval"]
        types = sorted({e["event_type"] for e in ev})
        self.report["phaseA_types"] = types
        self.check("process_telemetry", {"process_start", "process_exit"} <= set(types), types)
        self.check("network_telemetry", any(e["event_type"] == "net_connect" and str(LISTEN_PORT) in e["resource"]
                                            for e in ev), "net_connect to the local test listener")
        self.check("file_telemetry", {"file_create", "file_delete"} <= set(types), "create/delete under the watch dir")
        self.check("open_file_seen", any(e["event_type"] in ("file_open", "file_read") and "held" in e["resource"]
                                         for e in ev), "file held open by the agent")
        integ = sorted({e.get("integrity") for e in ev})
        self.check("events_signed_and_verified", integ == ["verified"], integ)

        # phase B: server outage while the agent works
        self.stop_server()
        t_down = time.time()
        self.agent("phaseB")
        time.sleep(max(0, 15 - (time.time() - t_down)))
        self.start_server()
        tok = self.http("/api/auth/login", body={"username": "admin", "password": self.admin_pw})["token"]
        time.sleep(20)   # a heartbeat (15 s) reports the failures once delivery works again
        ev = self.events(tok)
        b = [e for e in ev if e["agent_id"] == "kxval" and "phaseB" in (e.get("resource") or "")]
        col = self.http("/api/collectors", tok)
        hwcol = next((c for c in col if str(c.get("instance", "")).startswith("hostwatch@")), {})
        health = {k: hwcol.get(k) for k in ("status", "delivery_failures", "queue_depth", "reconnect_state",
                                             "missing_events", "still_missing_events", "declares_capabilities")}
        self.report["collector_health_after_outage"] = health
        self.check("reconnect_delivers_buffered_events", len(b) > 0,
                   f"{len(b)} phaseB events arrived after a {round(time.time() - t_down)} s outage window")
        self.check("outage_visible_in_health", (health.get("delivery_failures") or 0) > 0, health)
        self.check("no_events_lost", (health.get("still_missing_events") or 0) == 0, health)
        self.check("health_reporting", health.get("status") == "reporting" and health.get("declares_capabilities"),
                   health)

        # shutdown: an event made just before the stop must still arrive
        marker = self.work / "shutdown-marker.txt"
        marker.write_text("x")
        time.sleep(1.4)     # seen by a poll, still in the collector's buffer (max age 2 s)
        stop = self.stop_collector(hw)
        self.report["shutdown"] = stop
        time.sleep(2)
        arrived = any("shutdown-marker" in (e.get("resource") or "") for e in self.events(tok))
        self.check("clean_shutdown", stop["exit_code"] == 0, stop)
        self.check("buffered_events_flushed_on_stop", arrived, "event created 1.4 s before the stop signal")

        # resources
        if self.samples:
            cpu = sorted(s["cpu_percent"] for s in self.samples)
            rss = [s["rss_mb"] for s in self.samples]
            res = {"process": self.report.get("measured_process"), "samples": len(cpu), "cpu_percent_median": cpu[len(cpu) // 2], "cpu_percent_max": cpu[-1],
                   "rss_mb_max": round(max(rss), 1), "cpu_count": psutil.cpu_count()}
            self.report["resources"] = res
            self.check("resource_usage_recorded", True, res)

        self.stop_server()
        self.permission_probe()

        errs = (self.dir / "hostwatch.err").read_text(errors="replace")
        self.report["hostwatch_stderr_tail"] = errs[-1500:]
        self.report["finished"] = now()
        ok = all(c["ok"] for c in self.report["checks"].values())
        self.report["result"] = "PASS" if ok else "FAIL"
        (self.dir / "report.json").write_text(json.dumps(self.report, indent=2, default=str))
        md = [f"# Native collector validation: {self.report['result']}", "",
              f"`{json.dumps(self.report['identity'])}`", "", "| Check | Result | Detail |", "|---|---|---|"]
        md += [f"| {k} | {'PASS' if v['ok'] else 'FAIL'} | {json.dumps(v['detail'], default=str)[:300]} |"
               for k, v in self.report["checks"].items()]
        (self.dir / "report.md").write_text("\n".join(md) + "\n")
        print("\nRESULT:", self.report["result"])
        print("report:", self.dir / "report.json")
        print("report:", self.dir / "report.md")
        return ok


if __name__ == "__main__":
    r = Run()
    try:
        passed = r.main()
    finally:
        r.stop_server()
    sys.exit(0 if passed else 1)
