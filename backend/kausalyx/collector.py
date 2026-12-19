"""Real telemetry collector for Python agent processes, built on PEP 578 audit hooks.

`install()` registers a `sys.addaudithook` callback inside an agent process. The interpreter itself raises
the audit events (file opens, socket connects, subprocess launches, chmod), so the record does not depend on
anything the agent or its model *says* it did. Each record is sequenced per collector instance and HMAC-signed,
then appended to a spool file through a raw file descriptor (os.write raises no audit event, so the hook cannot
recurse).

Limits (stated plainly): an audit hook lives inside the process it watches. Code that controls that process
can stop emitting (that shows up as a sequence gap / silent collector) but cannot forge valid signatures
without the key. Native extensions that make syscalls directly are not seen. This is process-level
instrumentation for lab agents, not host-level monitoring.
"""

from __future__ import annotations

import fnmatch
import itertools
import json
import os
import secrets
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from . import integrity

SOURCE = "lab-audit-hook"
_FILE_EVENTS = {"open"}
_WATCHED = {"open", "socket.connect", "subprocess.Popen", "os.chmod", "os.rename", "os.remove", "socket.getaddrinfo"}


class AuditCollector:
    def __init__(self, spool: str, identity: dict[str, str], key: bytes | None, watch_root: str,
                 allowed_read: list[str], allowed_write: list[str]):
        self.fd = os.open(spool, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        self.identity, self.key = identity, key
        self.root = os.path.normcase(os.path.abspath(watch_root))
        self.allowed_read, self.allowed_write = allowed_read, allowed_write
        # v1: a random start nonce, so a restarted collector that gets the same pid (e.g. pid 1 in a container)
        # starts a new sequence stream instead of reusing numbers the server has already seen
        self.instance = f"{SOURCE}@{identity['host_id']}:{os.getpid()}:{secrets.token_hex(4)}"
        self.seq = itertools.count(1)
        self.local = threading.local()

    # ----------------------------------------------------------------- mapping
    def _rel(self, path: Any) -> str | None:
        """Lab-root-relative POSIX path, or None for files outside the lab (interpreter imports etc.)."""
        if not isinstance(path, (str, bytes, os.PathLike)) or isinstance(path, int):
            return None
        p = os.path.normcase(os.path.abspath(os.fsdecode(path)))
        if not p.startswith(self.root + os.sep):
            return None
        return "/" + os.path.relpath(p, self.root).replace(os.sep, "/")

    def _policy(self, path: str, writing: bool) -> str:
        allowed = self.allowed_write if writing else self.allowed_read + self.allowed_write
        return "allow" if any(fnmatch.fnmatch(path, g) for g in allowed) else "deny"

    def map(self, event: str, args: tuple[Any, ...]) -> dict[str, Any] | None:
        if event == "open":
            path = self._rel(args[0])
            if path is None:
                return None
            mode = str(args[1] or "r") if len(args) > 1 else "r"
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            writing = any(c in mode for c in "wax+") or bool(flags & (os.O_WRONLY | os.O_RDWR))
            return {"category": "file", "event_type": "file_write" if writing else "file_read", "resource": path,
                    "action": "write" if writing else "read", "expected_policy": self._policy(path, writing)}
        if event == "os.chmod":
            path = self._rel(args[0])
            if path is None:
                return None
            return {"category": "permission", "event_type": "chmod", "resource": path, "action": "chmod",
                    "expected_policy": self._policy(path, True), "metadata": {"mode": oct(args[1])}}
        if event in ("os.rename", "os.remove"):
            path = self._rel(args[0])
            if path is None:
                return None
            return {"category": "file", "event_type": "file_rename" if event == "os.rename" else "file_delete",
                    "resource": path, "action": event.split(".")[1], "expected_policy": self._policy(path, True)}
        if event == "socket.connect":
            addr = args[1]
            if not (isinstance(addr, tuple) and len(addr) >= 2):
                return None
            return {"category": "network", "event_type": "net_connect", "resource": f"{addr[0]}:{addr[1]}",
                    "action": "connect", "expected_policy": "unspecified"}
        if event == "socket.getaddrinfo":
            return {"category": "dns", "event_type": "dns_query", "resource": str(args[0]), "action": "resolve",
                    "expected_policy": "unspecified"}
        if event == "subprocess.Popen":
            exe, argv = args[0], args[1]
            cmd = " ".join(os.fsdecode(a) for a in argv) if isinstance(argv, (list, tuple)) else str(argv or exe)
            return {"category": "process", "event_type": "process_start", "resource": cmd[:200], "action": "exec",
                    "expected_policy": "unspecified"}
        return None

    # ----------------------------------------------------------------- hook
    def hook(self, event: str, args: tuple[Any, ...]) -> None:
        if event not in _WATCHED or getattr(self.local, "busy", False):
            return
        self.local.busy = True
        try:
            m = self.map(event, args)
            if m:
                self.write(m)
        except Exception:  # noqa: BLE001 - a collector bug must never crash the agent
            pass
        finally:
            self.local.busy = False

    def write(self, m: dict[str, Any]) -> None:
        meta = {**m.pop("metadata", {}), "role": self.identity.get("role"), "pid": os.getpid(),
                "collector_instance": self.instance, "seq": next(self.seq), "audit_event": True}
        raw = {"event_id": f"lab-{uuid.uuid4().hex[:16]}",
               "timestamp": datetime.now(timezone.utc).isoformat(),
               "agent_id": self.identity["agent_id"], "workload_id": self.identity["workload_id"],
               "sandbox_id": self.identity["sandbox_id"], "host_id": self.identity["host_id"],
               "observed": f"python audit event: {m['action']} {m['resource']}", "source": SOURCE,
               "metadata": meta, **m}
        if self.key:
            raw[integrity.SIGNATURE_FIELD] = integrity.sign(raw, self.key)
        os.write(self.fd, (json.dumps(raw) + "\n").encode())


def install(spool: str, identity: dict[str, str], key: bytes | None, watch_root: str,
            allowed_read: list[str], allowed_write: list[str]) -> AuditCollector:
    c = AuditCollector(spool, identity, key, watch_root, allowed_read, allowed_write)
    sys.addaudithook(c.hook)  # cannot be removed for the life of the process (PEP 578)
    return c


def read_spool(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def wait_quiet(path: str, quiet_s: float = 0.5, timeout_s: float = 10.0) -> None:
    """Wait until the spool stops growing."""
    end, last = time.time() + timeout_s, -1
    while time.time() < end:
        size = os.path.getsize(path) if os.path.exists(path) else 0
        if size == last:
            return
        last = size
        time.sleep(quiet_s)
