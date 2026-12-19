"""hostwatch: an out-of-process runtime collector for agent processes on one host (psutil based).

    python -m kausalyx.hostwatch --agent research=python:research_agent.py --watch /srv/agents \
        --config /etc/agent-sandbox.yaml --url http://127.0.0.1:8000

Unlike the audit-hook collector (kausalyx.collector), this runs as its own process, so an agent cannot
silence it from inside. It polls the OS and reports, for the process trees of the agents it is told about:

  observed      process start/exit with parent and ancestry, outbound TCP/UDP connections per process,
                file create/modify/delete under watched directories, content changes of sandbox config
                files, container lifecycle (only if the `docker` CLI can reach a daemon), its own heartbeat.
  partial       file reads: only files an agent process still holds open when the collector polls.
  not observed  DNS lookups (no portable unprivileged source; the in-process audit-hook collector does see them),
                anything shorter-lived than the poll interval, processes outside the configured agent trees,
                connections of processes the collector's user is not allowed to inspect.

The heartbeat carries this capability manifest, so the UI states what this collector can and cannot see
instead of implying coverage. Events are sequenced per collector instance (gaps become `telemetry_gap`)
and HMAC-signed when KX_HOSTWATCH_KEY is set. Polling is a deliberate trade-off: no kernel module, no
privileges, but short events can be missed. Use eBPF/auditd/ETW for production-grade host coverage.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

from . import __version__, integrity

SOURCE = "hostwatch"
CAPABILITIES = {
    "process_start": "observed (polling; processes shorter than the interval can be missed)",
    "process_ancestry": "observed (parent chain up to 4 levels)",
    "net_connect": "observed (per-process sockets; needs permission to inspect the process)",
    "file_write": "observed under watched directories (create/modify/delete by snapshot diff)",
    "file_read": "partially observed: files an agent process holds open at poll time (open_files); short reads "
                 "between polls are missed. Read vs write mode is known on Linux only; elsewhere reported as file_open",
    "dns_query": "not observed (no portable unprivileged DNS source)",
    "sandbox_config_change": "observed for listed config files (content hash)",
    "container_lifecycle": "observed only when the docker CLI can reach a daemon",
}


def _proc_fds(pid: int) -> list[tuple[str, str | None]] | None:
    """Linux fallback for open files: (path, mode) per descriptor under /proc/<pid>/fd, or None if unreadable."""
    fd_dir = f"/proc/{pid}/fd"
    try:
        fds = os.listdir(fd_dir)
    except OSError:
        return None
    out: list[tuple[str, str | None]] = []
    for fd in fds:
        try:
            path = os.readlink(f"{fd_dir}/{fd}")
        except OSError:
            continue
        if not path.startswith("/") or path.startswith(("/dev/", "/proc/", "/sys/")) or path.endswith(" (deleted)"):
            continue  # sockets, pipes, anon inodes, devices
        mode = None
        try:
            with open(f"/proc/{pid}/fdinfo/{fd}") as fi:
                flags = next((int(x.split()[1], 8) for x in fi if x.startswith("flags:")), None)
            if flags is not None:
                mode = {os.O_RDONLY: "r", os.O_WRONLY: "w", os.O_RDWR: "r+"}.get(flags & os.O_ACCMODE)
                if mode == "w" and flags & os.O_APPEND:
                    mode = "a"
        except (OSError, ValueError):
            pass
        out.append((path, mode))
    return out


class AgentMatcher:
    """`name=pattern`: a process whose name or command line contains pattern is the root of that agent."""

    def __init__(self, specs: list[str]):
        self.rules = [tuple(s.split("=", 1)) for s in specs]

    def root_agent(self, p: psutil.Process) -> str | None:
        try:
            name = p.name()
        except (psutil.Error, OSError):
            return None
        try:
            text = f"{name} {' '.join(p.cmdline())}"
        except psutil.AccessDenied:
            text = name  # another user's process: its command line is hidden, but a name rule can still match
        except (psutil.Error, OSError):
            return None
        return next((name for name, pat in self.rules if pat in text), None)


class HostWatch:
    def __init__(self, agents: list[str], watch: list[str], configs: list[str], emit, key: bytes | None,
                 host_id: str | None = None, interval: float = 1.0, heartbeat_s: float = 15.0):
        self.matcher, self.emit_raw, self.key = AgentMatcher(agents), emit, key
        self.watch, self.configs = [Path(w) for w in watch], [Path(c) for c in configs]
        self.host = host_id or socket.gethostname()
        # v1: a random start nonce, so a restarted collector that gets the same pid (e.g. pid 1 in a container)
        # starts a new sequence stream instead of reusing numbers the server has already seen
        self.instance = f"{SOURCE}@{self.host}:{os.getpid()}:{secrets.token_hex(4)}"
        self.seq = itertools.count(1)
        self.interval, self.heartbeat_s = interval, heartbeat_s
        self.owner: dict[int, str] = {}            # pid -> agent name for every process in an agent tree
        self.conns: set[tuple[int, str]] = set()
        self.opened: set[tuple[int, str]] = set()
        self.files = self._snapshot()
        self.hashes = {c: self._hash(c) for c in self.configs}
        self.counts = {"events": 0, "errors": 0, "polls": 0, "denied": 0}  # denied: inspections refused (permissions)
        self.lock = threading.Lock()
        # the collector's own process and its ancestors (a shell, su, a service manager) carry the --agent
        # patterns on their command lines; without this they would be reported as agent processes
        self.own: set[int] = {os.getpid()}
        try:
            self.own.update(a.pid for a in psutil.Process().parents())
        except (psutil.Error, OSError):
            pass
        self._scan(initial=True)

    # ------------------------------------------------------------------ emit
    def emit(self, agent: str, category: str, event_type: str, resource: str, action: str,
             observed: str, **meta: Any) -> None:
        with self.lock:
            raw = {"event_id": f"hw-{uuid.uuid4().hex[:16]}", "timestamp": datetime.now(timezone.utc).isoformat(),
                   "agent_id": agent, "workload_id": f"wl-{agent}", "sandbox_id": f"sbx-{agent}",
                   "host_id": self.host, "category": category, "event_type": event_type,
                   "resource": resource[:1000], "action": action, "observed": observed[:1000],
                   "source": SOURCE, "expected_policy": "unspecified",
                   "metadata": {**meta, "collector_instance": self.instance, "seq": next(self.seq)}}
            if self.key:
                raw[integrity.SIGNATURE_FIELD] = integrity.sign(raw, self.key)
            self.counts["events"] += 1
        self.emit_raw(raw)

    # ------------------------------------------------------------------ processes
    def _ancestry(self, p: psutil.Process) -> list[str]:
        out = []
        try:
            for a in p.parents()[:4]:
                out.append(f"{a.pid}:{a.name()}")
        except (psutil.Error, OSError):
            pass
        return out

    def _scan(self, initial: bool = False) -> None:
        alive: dict[int, psutil.Process] = {p.pid: p for p in psutil.process_iter()}
        for pid, p in alive.items():
            if pid in self.owner or pid in self.own:
                continue
            agent = self.matcher.root_agent(p)
            if agent is None:
                try:
                    agent = self.owner.get(p.ppid())
                except (psutil.Error, OSError):
                    continue
            if agent is None:
                continue
            self.owner[pid] = agent
            if initial:
                continue
            try:
                name, ppid = p.name(), p.ppid()
            except (psutil.Error, OSError):
                self.counts["errors"] += 1
                continue
            try:
                cmd = " ".join(p.cmdline()) or name
            except psutil.AccessDenied:
                cmd = name  # report the start with what is visible instead of dropping it
                self.counts["denied"] += 1
            except (psutil.Error, OSError):
                cmd = name
            try:
                user = p.username()
            except (psutil.Error, OSError):
                user = None
            self.emit(agent, "process", "process_start", cmd, "exec", f"new process {pid} ({name})",
                      pid=pid, ppid=ppid, ancestry=self._ancestry(p), user=user)
        for pid in [x for x in self.owner if x not in alive]:
            agent = self.owner.pop(pid)
            self.emit(agent, "process", "process_exit", str(pid), "exit", f"process {pid} exited", pid=pid)
        self._connections(alive)
        self._open_files(alive)

    def _open_files(self, alive: dict[int, psutil.Process]) -> None:
        for pid, agent in list(self.owner.items()):
            p = alive.get(pid)
            if p is None:
                continue
            try:
                handles = [(h.path, getattr(h, "mode", None)) for h in p.open_files()]  # mode: Linux only
            except psutil.AccessDenied:
                # psutil gives up on the whole process if any one descriptor points at a path this user cannot
                # stat (seen in the v1 native Linux run: an agent whose stdout went to an unreadable log hid
                # every read). On Linux, read the descriptors directly and skip only the ones we cannot see.
                handles = _proc_fds(pid)
                if handles is None:
                    self.counts["denied"] += 1  # not permitted for this process; counted, not silent
                    continue
            except (psutil.Error, OSError):
                continue
            for path, mode in handles:
                if (pid, path) in self.opened:
                    continue
                self.opened.add((pid, path))
                if mode and mode != "r":
                    continue  # writes are reported by the directory diff
                kind = "file_read" if mode == "r" else "file_open"
                self.emit(agent, "file", kind, path, "read" if mode == "r" else "open",
                          f"process {pid} holds {path} open" + (" for reading" if mode == "r" else ""),
                          pid=pid, mode=mode or "unknown", attribution="process", observed_via="open_files_poll")
        self.opened = {(pid, path) for pid, path in self.opened if pid in alive}

    def _connections(self, alive: dict[int, psutil.Process]) -> None:
        for pid, agent in list(self.owner.items()):
            p = alive.get(pid)
            if p is None:
                continue
            try:
                conns = p.net_connections(kind="inet")
            except psutil.AccessDenied:
                self.counts["denied"] += 1  # not permitted for this process; counted, not silent
                continue
            except (psutil.Error, OSError):
                continue
            for c in conns:
                if not c.raddr:
                    continue
                remote = f"{c.raddr.ip}:{c.raddr.port}"
                if (pid, remote) in self.conns:
                    continue
                self.conns.add((pid, remote))
                self.emit(agent, "network", "net_connect", remote, "connect", f"process {pid} connected to {remote}",
                          pid=pid, status=c.status, proto="tcp" if c.type == socket.SOCK_STREAM else "udp")

    # ------------------------------------------------------------------ files and config
    def _snapshot(self) -> dict[str, tuple[float, int]]:
        snap: dict[str, tuple[float, int]] = {}
        for root in self.watch:
            for dirpath, _dirs, files in os.walk(root):
                for f in files:
                    full = os.path.join(dirpath, f)
                    try:
                        st = os.stat(full)
                        snap[full] = (st.st_mtime, st.st_size)
                    except OSError:
                        pass
        return snap

    def _files(self) -> None:
        now = self._snapshot()
        for path, sig in now.items():
            if self.files.get(path) != sig:
                kind = "file_create" if path not in self.files else "file_write"
                self.emit(self._owner_of(path), "file", kind, path, "write", f"{kind.replace('_', ' ')} {path}",
                          size=sig[1], attribution="directory")
        for path in self.files.keys() - now.keys():
            self.emit(self._owner_of(path), "file", "file_delete", path, "delete", f"deleted {path}",
                      attribution="directory")
        self.files = now

    def _owner_of(self, path: str) -> str:
        # shortcut: a polled diff cannot tell which process wrote a file; attribute by agent name in the path,
        # else to the host. Upgrade to fanotify/ETW if per-process file attribution is needed.
        names = {a for a, _ in self.matcher.rules}
        return next((a for a in names if f"{os.sep}{a}" in path or f"/{a}" in path), f"host:{self.host}")

    @staticmethod
    def _hash(path: Path) -> str | None:
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return None

    def _config(self) -> None:
        for c in self.configs:
            h = self._hash(c)
            if h != self.hashes.get(c):
                self.emit(f"host:{self.host}", "policy", "sandbox_config_change", str(c), "modify",
                          f"sandbox config {c} changed", before=self.hashes.get(c), after=h)
                self.hashes[c] = h

    # ------------------------------------------------------------------ containers
    def docker_events(self, stop: threading.Event) -> None:
        exe = shutil.which("docker")
        if not exe:
            return
        proc = subprocess.Popen([exe, "events", "--format", "{{json .}}", "--filter", "type=container"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        for line in proc.stdout or []:
            if stop.is_set():
                break
            try:
                d = json.loads(line)
            except ValueError:
                continue
            name = d.get("Actor", {}).get("Attributes", {}).get("name", d.get("id", "?")[:12])
            action = str(d.get("Action", d.get("status", "?")))  # e.g. "exec_start: sh -c ..." -> exec_start
            verb = action.split(":")[0].strip()[:40] or "unknown"
            self.emit(f"container:{name}"[:128], "container", f"container_{verb}", name, verb,
                      f"container {name}: {action}",
                      image=d.get("Actor", {}).get("Attributes", {}).get("image"))
        proc.terminate()

    # ------------------------------------------------------------------ loop
    def heartbeat(self) -> None:
        self.emit(f"collector:{SOURCE}-{self.host}"[:128], "collector", "collector_heartbeat", self.instance, "heartbeat",
                  f"{SOURCE} alive, watching {len(self.owner)} agent processes",
                  capabilities=CAPABILITIES, counters={**self.counts,
                                                       "dropped_unsent": int(getattr(self.emit_raw, "dropped", 0))},
                  heartbeat_s=self.heartbeat_s,
                  agents=sorted(set(self.owner.values())),
                  # v1 health: delivery state as the collector sees it, its version and configuration (no secrets)
                  delivery=dict(getattr(self.emit_raw, "state", {}) or {"mode": "stdout"}),
                  version=__version__, platform=sys.platform,
                  config={"interval_s": self.interval, "watch_dirs": len(self.watch), "config_files": len(self.configs),
                          "agent_rules": len(self.matcher.rules), "signed": self.key is not None})

    def poll(self) -> None:
        self.counts["polls"] += 1
        for step in (self._scan, self._files, self._config):
            try:
                step()
            except Exception:  # noqa: BLE001 - one failing source must not stop the others; counted
                self.counts["errors"] += 1

    def run(self, stop: threading.Event, duration: float | None = None) -> None:
        threading.Thread(target=self.docker_events, args=(stop,), daemon=True).start()
        end = time.time() + duration if duration else None
        next_beat = 0.0
        while not stop.is_set() and (end is None or time.time() < end):
            if time.time() >= next_beat:
                self.heartbeat()
                next_beat = time.time() + self.heartbeat_s
            self.poll()
            tick = getattr(self.emit_raw, "tick", None)
            if tick is not None:  # let a buffering emitter send events that have waited too long
                with self.lock:
                    tick()
            stop.wait(self.interval)


def http_emitter(url: str, token: str, batch: int = 50, max_age_s: float = 2.0, clock=time.monotonic):
    """Buffer and POST to /api/ingest. A failed POST keeps the events for the next attempt (bounded).

    The buffer is sent when it holds `batch` events, on a heartbeat, or (v0.2) once its oldest event has
    waited `max_age_s`; the collector loop calls `tick()` after every poll. Before v0.2 a quiet host's
    events waited for the next heartbeat (up to 15 s) before they left the machine.
    """
    buf: list[dict[str, Any]] = []
    oldest: list[float] = []  # enqueue time of buf[0], if any
    # v1: delivery health reported in each heartbeat (the heartbeat itself is sent only once delivery works again,
    # so the server sees the failures that happened while it was unreachable)
    state: dict[str, Any] = {"mode": "http", "queue_depth": 0, "delivery_failures": 0, "consecutive_failures": 0,
                             "connected": None, "last_success_wall": None, "last_error": None}

    def flush() -> None:
        if not buf:
            return
        req = urllib.request.Request(f"{url.rstrip('/')}/api/ingest", method="POST",
                                     data=json.dumps({"events": buf[:500]}).encode(),
                                     headers={"content-type": "application/json", "x-kausalyx-ingest-token": token})
        try:
            urllib.request.urlopen(req, timeout=10).read()
            del buf[:500]
            state.update(connected=True, consecutive_failures=0, last_success_wall=round(time.time(), 3))
        except OSError as exc:
            over = max(0, len(buf) - 5000)
            del buf[:over]  # keep at most 5000 pending; the dropped ones show up as a seq gap
            emit.dropped += over  # type: ignore[attr-defined]  # reported in the next heartbeat
            # the error class and HTTP status only: never the URL's credentials or the token
            code = getattr(exc, "code", None)
            state.update(connected=False, last_error=f"{type(exc).__name__}{f' {code}' if code else ''}",
                         delivery_failures=state["delivery_failures"] + 1,
                         consecutive_failures=state["consecutive_failures"] + 1)
        state["queue_depth"] = len(buf)
        oldest[:] = [clock()] if buf else []  # retry pending events after another max_age_s, not every poll

    def emit(raw: dict[str, Any]) -> None:
        if not buf:
            oldest[:] = [clock()]
        buf.append(raw)
        if len(buf) >= batch or raw["event_type"] == "collector_heartbeat" or clock() - oldest[0] >= max_age_s:
            flush()

    def tick() -> None:
        if buf and oldest and clock() - oldest[0] >= max_age_s:
            flush()
    emit.flush = flush  # type: ignore[attr-defined]
    emit.tick = tick  # type: ignore[attr-defined]
    emit.dropped = 0  # type: ignore[attr-defined]
    emit.state = state  # type: ignore[attr-defined]
    return emit


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--agent", action="append", default=[], help="name=substring of process name/cmdline")
    ap.add_argument("--watch", action="append", default=[], help="directory to watch for file changes")
    ap.add_argument("--config", action="append", default=[], help="sandbox config file to hash")
    ap.add_argument("--url", help="Kausalyx server; otherwise events are printed as JSON lines")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--duration", type=float, help="stop after this many seconds")
    a = ap.parse_args()
    if not a.agent:
        ap.error("at least one --agent is required: hostwatch only reports on configured agent process trees")
    key = os.getenv("KX_HOSTWATCH_KEY", "").encode() or None
    if a.url:
        token = os.getenv("KX_INGEST_TOKEN")
        if not token:
            ap.error("KX_INGEST_TOKEN must be set to post to a server")
        emit = http_emitter(a.url, token)
    else:
        def emit(raw: dict[str, Any]) -> None:
            print(json.dumps(raw), flush=True)
    stop = threading.Event()
    # v1: a service manager stops the collector with SIGTERM; stop the loop and flush what is buffered instead
    # of dying with events still in memory
    import signal
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    if hasattr(signal, "SIGBREAK"):
        # Windows: Ctrl-Break (and service wrappers that send it) killed the process before the final flush,
        # losing buffered events (exit 0xC000013A in the v1 Windows run). Stop the loop and flush instead.
        signal.signal(signal.SIGBREAK, lambda *_: stop.set())
    try:
        HostWatch(a.agent, a.watch, a.config, emit, key, interval=a.interval).run(stop, a.duration)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        getattr(emit, "flush", lambda: None)()


if __name__ == "__main__":
    main()
