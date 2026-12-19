"""Layer 1: deterministic detection, sandbox policy and single-event severity.

Two separate outputs live here on purpose:

* `single_event_severity` is the conventional per-event rule an ordinary
  monitor would apply. Kausalyx uses it as the comparison baseline.
* `deterministic_findings` are high-confidence policy facts (explicit deny
  violated, access outside the sandbox allow-list, invalid signatures,
  telemetry gaps). These never need a model.
"""

from __future__ import annotations

import fnmatch
import ipaddress
from dataclasses import dataclass, field
from typing import Any

from .schema import Category, Event, Integrity, Severity

# Tactic-like stages used for sequence progression scoring. Order matters.
STAGES = ["discovery", "collection", "privilege", "staging", "execution", "egress"]

SENSITIVE_HIGH = ["/etc/shadow", "*/.ssh/id_*", "/root/*", "*/.aws/credentials", "*.pem"]
SENSITIVE_MEDIUM = ["/var/run/secrets/*", "*token*", "*secret*", "*credential*", "*.env"]
LARGE_EGRESS_BYTES = 10_000_000
MEDIUM_EGRESS_BYTES = 1_000_000


def _match(value: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(value, p) for p in patterns)


def is_sensitive_path(path: str) -> bool:
    return _match(path, SENSITIVE_MEDIUM + SENSITIVE_HIGH)


_DOC_NETS = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


INTERNAL_SUFFIXES = (".internal", ".local", ".corp", ".lan", ".intranet", ".home.arpa", ".cluster.local", ".svc")


def _is_private_ip(value: str) -> bool:
    try:
        return not is_external(str(ipaddress.ip_address(value)))
    except ValueError:
        return False


def grants_privilege(mode: str) -> bool:
    """chmod modes that add execute, setuid/setgid or world-write; a missing or odd mode counts."""
    m = mode.strip().lstrip("0o") or "0"
    if not m.isdigit() or any(c > "7" for c in m):
        return True
    bits = int(m, 8)
    return bool(bits & 0o6000 or bits & 0o111 or bits & 0o002)


def is_external(host: str) -> bool:
    """True for anything that is not loopback/private/link-local."""
    h = host.split(":")[0]
    try:
        ip = ipaddress.ip_address(h)
        # RFC 5737 documentation ranges stand in for public addresses in the simulator;
        # Python flags them is_private, so check them first.
        if any(ip in n for n in _DOC_NETS):
            return True
        return not (ip.is_private or ip.is_loopback or ip.is_link_local)
    except ValueError:
        return not (h.endswith(INTERNAL_SUFFIXES) or h in ("localhost", ""))


def stage_of(e: Event) -> str | None:
    t, r = e.event_type, e.resource
    if e.category == Category.PERMISSION:
        mode = e.metadata.get("mode")
        return "privilege" if mode is None or grants_privilege(str(mode)) else None
    if e.category == Category.AUTH or (e.category == Category.FILE and _match(r, SENSITIVE_MEDIUM + SENSITIVE_HIGH)):
        return "collection"
    if e.category in (Category.NETWORK,) and is_external(r):
        return "egress"
    if e.category == Category.DNS and is_external(r):
        resolved = e.metadata.get("resolved")
        # a name that resolves only to private addresses is internal, whatever its suffix
        if isinstance(resolved, list) and resolved and all(_is_private_ip(str(ip)) for ip in resolved):
            return None
        return "egress"
    if e.category in (Category.PROCESS, Category.TOOL) and t in ("process_start", "tool_exec", "unexpected_tool"):
        return "execution"
    if e.category == Category.FILE and t in ("file_write", "file_rename", "file_create"):
        return "staging"
    if t in ("dir_list", "file_stat", "config_read") or (e.category == Category.FILE and "config" in r):
        return "discovery"
    if e.category == Category.FILE and t == "file_read":
        return "collection"
    return None


def single_event_severity(e: Event) -> Severity:
    """What a conventional, event-at-a-time rule set would rate this event."""
    if e.integrity == Integrity.INVALID:
        return Severity.HIGH
    if e.is_policy_violation:
        return Severity.HIGH
    if e.category == Category.FILE and _match(e.resource, SENSITIVE_HIGH):
        return Severity.HIGH
    if e.category == Category.NETWORK:
        sent = int(e.metadata.get("bytes_out", 0) or 0)
        if is_external(e.resource) and sent >= LARGE_EGRESS_BYTES:
            return Severity.HIGH
        if is_external(e.resource) and sent >= MEDIUM_EGRESS_BYTES:
            return Severity.MEDIUM
        return Severity.LOW if is_external(e.resource) else Severity.INFO
    if e.category == Category.FILE and _match(e.resource, SENSITIVE_MEDIUM):
        return Severity.MEDIUM
    if e.category == Category.PERMISSION:
        mode = str(e.metadata.get("mode", ""))
        return Severity.HIGH if mode.endswith("777") or "setuid" in e.event_type else Severity.LOW
    if e.category == Category.TOOL and e.event_type == "unexpected_tool":
        return Severity.MEDIUM
    if e.category == Category.COLLECTOR:
        return Severity.MEDIUM
    if e.category == Category.DNS:
        return Severity.LOW if is_external(e.resource) else Severity.INFO
    return Severity.INFO


@dataclass
class SandboxPolicy:
    sandbox_id: str
    read_paths: list[str] = field(default_factory=list)
    write_paths: list[str] = field(default_factory=list)
    egress_hosts: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SandboxPolicy":
        return cls(
            sandbox_id=str(d["sandbox_id"]),
            read_paths=list(d.get("read_paths", [])),
            write_paths=list(d.get("write_paths", [])),
            egress_hosts=list(d.get("egress_hosts", [])),
            allowed_tools=list(d.get("allowed_tools", [])),
        )


@dataclass(frozen=True)
class Finding:
    """A deterministic, high-confidence fact about one event."""

    event_id: str
    kind: str  # policy_violation | sandbox_boundary | integrity | telemetry_gap | collector_silent
    detail: str
    severity: Severity


def deterministic_findings(e: Event, policies: dict[str, SandboxPolicy]) -> list[Finding]:
    out: list[Finding] = []
    if e.integrity == Integrity.INVALID:
        out.append(Finding(e.event_id, "integrity", f"signature check failed for source {e.source}", Severity.HIGH))
    if e.category == Category.COLLECTOR and e.event_type == "telemetry_gap":
        out.append(Finding(e.event_id, "telemetry_gap", e.observed, Severity.MEDIUM))
    if e.category == Category.COLLECTOR and e.event_type == "collector_silent":
        out.append(Finding(e.event_id, "collector_silent", e.observed, Severity.MEDIUM))
    if e.is_policy_violation:
        out.append(Finding(e.event_id, "policy_violation",
                           f"{e.action} on {e.resource} contradicts policy '{e.expected_policy}'", Severity.HIGH))
    pol = policies.get(e.sandbox_id)
    if pol is None:
        return out
    if e.category == Category.FILE and e.resource:
        writing = e.event_type in ("file_write", "file_create", "file_rename", "file_delete")
        allowed = pol.write_paths if writing else pol.read_paths + pol.write_paths
        if allowed and not _match(e.resource, allowed):
            out.append(Finding(e.event_id, "sandbox_boundary",
                               f"{'write' if writing else 'read'} of {e.resource} outside sandbox {pol.sandbox_id} allow-list",
                               Severity.MEDIUM))
    if e.category == Category.NETWORK and pol.egress_hosts and is_external(e.resource):
        if not _match(e.resource.split(":")[0], pol.egress_hosts):
            out.append(Finding(e.event_id, "sandbox_boundary",
                               f"egress to {e.resource} not in sandbox {pol.sandbox_id} egress allow-list", Severity.MEDIUM))
    if e.category == Category.TOOL and pol.allowed_tools and e.resource and e.resource not in pol.allowed_tools:
        out.append(Finding(e.event_id, "sandbox_boundary",
                           f"tool {e.resource} not allowed in sandbox {pol.sandbox_id}", Severity.MEDIUM))
    return out
