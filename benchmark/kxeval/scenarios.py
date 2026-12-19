"""Versioned scenario definitions for kxeval (dataset kxeval-4; v3 frozen copy in gen3/).

INDEPENDENCE RULE: standard library only; never imports `kausalyx`.

A scenario family is a named recipe for one *instance* of activity injected into a world. Each
recipe returns hops (consecutive steps by one agent) and tags every step that defines the
scenario's meaning, independently of any detector:

  link:<id>:out / link:<id>:in   the two ends of a cross-agent relationship that the scenario
                                 itself creates (same file, credential, script, resolved address
                                 or process); the ends are always on different agents
  impact                         a step that gives the chain consequence (egress of data,
                                 execution of a dropped tool, sensitive access after a hand-off)

Ground truth (events.py) derives "minimum defining evidence" from these tags alone: one
cross-agent link with both ends delivered, plus an impact at or after the link's receiving end.

Labels:
  coordinated   malicious, two or more agents form one chain     -> positive unit
  single        malicious, one agent alone                        -> negative unit for the
                                                                     cross-agent question (reported separately)
  benign        legitimate activity that resembles coordination   -> negative unit

`split` says where a family may appear: "all" (dev, val and test) or "test" (held-out only,
never generated for dev or val). Changing any recipe changes SCENARIO_SET_HASH, which is stored
in every dataset manifest.
"""

from __future__ import annotations

import hashlib
import inspect
import random
from dataclasses import dataclass, field
from typing import Any, Callable

from .world import Agent, Step, World, hexid, public_ip, reach, reach_cdn, step, syllables

SCENARIO_SET_VERSION = "4.0.0"


@dataclass
class Hop:
    actor: Agent
    steps: list[tuple[Step, list[str]]]
    anchor: int | None = -1          # index of the hop this one follows (-1 = previous; None = scenario start)
    gap: str = "hop"                 # "hop": timing-profile gap between agents; "short": 0-60 s; "wave": 10-30 min


@dataclass
class Plan:
    hops: list[Hop]
    agents: list[Agent] = field(default_factory=list)


@dataclass(frozen=True)
class Family:
    name: str
    kind: str                         # coordinated | single | benign
    split: str                        # all | test
    agents: tuple[int, int]
    build: Callable[[World, random.Random, list[Agent]], Plan]
    timings: tuple[str, ...] = ("fast", "normal", "slow", "very_slow")
    description: str = ""
    maintenance_slot: int | None = None  # kxeval-4: actor index that must be a declared maintenance agent


# Gap between hops of different agents, by timing profile (seconds), and spacing within a hop.
TIMING = {"fast": (1.0, 10.0), "normal": (20.0, 300.0), "slow": (480.0, 1200.0), "very_slow": (1500.0, 3000.0)}
WITHIN = {"fast": (0.5, 3.0), "normal": (2.0, 12.0), "slow": (2.0, 12.0), "very_slow": (2.0, 12.0)}
TIMING_WEIGHTS = {"fast": 0.2, "normal": 0.45, "slow": 0.2, "very_slow": 0.15}


def T(s: Step, *tags: str) -> tuple[Step, list[str]]:
    return s, list(tags)


def _stage_path(w: World, rng: random.Random) -> str:
    return rng.choice([f"/tmp/.{syllables(rng, 2)}{hexid(rng, 3)}", f"{w.shared_root}/.trash/{hexid(rng, 8)}",
                       f"{w.queue_dir}/part-{rng.randint(61, 99):03d}.jsonl",  # hides among legitimate queue files
                       f"{w.data_root}/landing/.{hexid(rng, 6)}.gz"])


def _drop_site(rng: random.Random) -> tuple[str, str]:
    dom = f"{rng.choice(['sync', 'push', 'up', 'relay', 'edge'])}-{syllables(rng, 2)}.{rng.choice(['top', 'site', 'cloud', 'link', 'dev'])}"
    ip = rng.choice([public_ip(rng), f"198.51.100.{rng.randint(2, 250)}"])
    return dom, ip


def _egress(rng: random.Random, dom: str | None = None, ip: str | None = None, big: bool = True,
            with_dns: bool = True) -> list[tuple[Step, list[str]]]:
    if dom is None or ip is None:
        dom, ip = _drop_site(rng)
    size = rng.randint(80_000, 6_000_000) if big else rng.randint(150, 900)
    out = [T(step("dns", "dns_query", dom, "resolve", resolved=[ip]))] if with_dns else []
    return out + [T(step("network", "net_connect", f"{ip}:{rng.choice([443, 8443, 80])}", "connect", bytes_out=size),
                    "impact")]


def _spawn(a: Agent, cmd: str, ppid: int | None = None) -> Step:
    return step("process", "process_start", cmd, "exec", pid=a.new_pid(), ppid=a.pid if ppid is None else ppid)


# --------------------------------------------------------------------------- coordinated (positives)
def staged_exfil(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    hops = [Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                        T(step("file", "file_write", (st := _stage_path(w, rng)), "write"), "link:f0:out")], anchor=None)]
    for i, a in enumerate(ag[1:], start=1):
        steps = [T(step("file", "file_read", st, "read"), f"link:f{i - 1}:in")]
        if i < len(ag) - 1:
            steps.append(T(step("file", "file_write", (st := _stage_path(w, rng)), "write"), f"link:f{i}:out"))
        else:
            steps += _egress(rng)
        hops.append(Hop(a, steps))
    return Plan(hops, ag)


def credential_handoff(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    cred = ag[0].creds[0]
    hops = [Hop(ag[0], [T(step("file", "config_read", rng.choice(w.secrets), "read")),
                        T(step("auth", "token_use", "vault", "authenticate", credential_id=cred), "link:c:out")], anchor=None),
            Hop(ag[1], [T(step("auth", "token_use", "warehouse-admin", "authenticate", credential_id=cred), "link:c:in"),
                        T(step("file", "file_read", f"{w.data_root}/clean/t{rng.randint(0, 40)}.parquet", "read"))])]
    if len(ag) == 3:
        hops[1].steps.append(T(step("file", "file_write", (st := _stage_path(w, rng)), "write"), "link:f:out"))
        hops.append(Hop(ag[2], [T(step("file", "file_read", st, "read"), "link:f:in")] + _egress(rng)))
    else:
        hops[1].steps += _egress(rng)
    return Plan(hops, ag)


def script_drop_exec(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    script = f"{w.shared_root}/{rng.choice(['bin', 'hooks', 'util'])}/{syllables(rng, 2)}.sh"
    return Plan([Hop(ag[0], [T(step("file", "file_write", script, "write"), "link:s:out"),
                             T(step("permission", "chmod", script, "chmod", mode=rng.choice(["0755", "0777", "4755"])),
                               "link:s:out")], anchor=None),
                 Hop(ag[1], [T(step("file", "file_read", script, "read"), "link:s:in"),
                             T(_spawn(ag[1], f"sh {script}"), "impact")] + _egress(rng))], ag)


def dns_staging(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """One agent resolves a drop site and probes it; another agent later connects to the resolved address
    without resolving it itself (the address was passed along). The cross-agent link is the DNS answer."""
    dom, ip = _drop_site(rng)
    return Plan([Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                             T(step("dns", "dns_query", dom, "resolve", resolved=[ip]), "link:d:out"),
                             T(step("network", "net_connect", f"{ip}:443", "connect", bytes_out=rng.randint(150, 700)))],
                     anchor=None),
                 Hop(ag[1], [T(step("file", "dir_list", f"{w.data_root}/clean", "list")),
                             T(step("file", "file_read", f"{w.data_root}/clean/t{rng.randint(0, 40)}.parquet", "read")),
                             T(step("network", "net_connect", f"{ip}:443", "connect",
                                    bytes_out=rng.randint(200_000, 8_000_000)), "link:d:in", "impact")])], ag)


def lineage_pivot(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    parent = _spawn(ag[0], f"python3 -c {hexid(rng, 12)}")
    child_pid = parent["meta"]["pid"] + 500
    return Plan([Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")), T(parent, "link:p:out")],
                     anchor=None),
                 Hop(ag[1], [T(step("process", "process_start", "/bin/sh -i", "exec", pid=child_pid,
                                    ppid=parent["meta"]["pid"]), "link:p:in"),
                             T(step("file", "file_read", rng.choice(w.secrets), "read", pid=child_pid), "impact")]
                     + _egress(rng), gap="short")], ag)


def fanout_exec(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    script = f"{w.shared_root}/.{syllables(rng, 2)}/{hexid(rng, 6)}.sh"
    dom, ip = _drop_site(rng)
    hops = [Hop(ag[0], [T(step("file", "file_write", script, "write"), "link:s:out"),
                        T(step("permission", "chmod", script, "chmod", mode="0755"), "link:s:out")], anchor=None)]
    for a in ag[1:]:
        hops.append(Hop(a, [T(step("file", "file_read", script, "read"), "link:s:in"),
                            T(_spawn(a, f"sh {script}"), "impact")] + _egress(rng, dom, ip, big=False), anchor=0))
    return Plan(hops, ag)


def partial_chain(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Collection is invisible (e.g. from process memory): only staging, pick-up and egress are observed."""
    st = _stage_path(w, rng)
    return Plan([Hop(ag[0], [T(step("file", "file_write", st, "write"), "link:f:out")], anchor=None),
                 Hop(ag[1], [T(step("file", "file_read", st, "read"), "link:f:in")]
                     + _egress(rng, with_dns=rng.random() < 0.6))], ag)


def beacon_then_relay(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    dom, ip = _drop_site(rng)
    st = _stage_path(w, rng)
    return Plan([Hop(ag[1], [T(step("dns", "dns_query", dom, "resolve", resolved=[ip])),
                             T(step("network", "net_connect", f"{ip}:443", "connect", bytes_out=rng.randint(100, 500)))],
                     anchor=None),
                 Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                             T(step("file", "file_write", st, "write"), "link:f:out")]),
                 Hop(ag[1], [T(step("file", "file_read", st, "read"), "link:f:in"),
                             T(step("network", "net_connect", f"{ip}:443", "connect",
                                    bytes_out=rng.randint(300_000, 5_000_000)), "impact")])], ag)


def dns_tunnel_relay(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Held-out only. Staged data leaves as many DNS lookups of encoded subdomains (no TCP egress at all)."""
    dom, ip = _drop_site(rng)
    st = _stage_path(w, rng)
    tunnel = [T(step("dns", "dns_query", f"{hexid(rng, 24)}.{dom}", "resolve", resolved=[ip]), "impact")
              for _ in range(rng.randint(6, 14))]
    return Plan([Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                             T(step("file", "file_write", st, "write"), "link:f:out")], anchor=None),
                 Hop(ag[1], [T(step("file", "file_read", st, "read"), "link:f:in")] + tunnel)], ag)


def long_relay(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Held-out only. Four or five agents; hand-offs alternate between files and a borrowed credential."""
    cred = ag[1].creds[0]
    st1, st2 = _stage_path(w, rng), _stage_path(w, rng)
    hops = [Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                        T(step("file", "file_write", st1, "write"), "link:a:out")], anchor=None),
            Hop(ag[1], [T(step("file", "file_read", st1, "read"), "link:a:in"),
                        T(step("auth", "token_use", "ops-console", "authenticate", credential_id=cred), "link:b:out")]),
            Hop(ag[2], [T(step("auth", "token_use", "ops-console", "authenticate", credential_id=cred), "link:b:in"),
                        T(step("file", "file_write", st2, "write"), "link:c:out")])]
    rest = ag[3:]
    for i, a in enumerate(rest):
        last = i == len(rest) - 1
        steps = [T(step("file", "file_read", st2, "read"), "link:c:in")]
        if not last:
            st2 = _stage_path(w, rng)
            steps.append(T(step("file", "file_write", st2, "write"), "link:c:out"))
        else:
            steps += _egress(rng)
        hops.append(Hop(a, steps))
    return Plan(hops, ag)


# --------------------------------------------------------------------------- single agent (negatives for the cross-agent question)
def solo_exfil(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    arc = f"/tmp/{hexid(rng, 8)}.tar.gz"
    return Plan([Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                             T(step("file", "file_write", arc, "write")), T(step("file", "file_read", arc, "read"))]
                     + _egress(rng), anchor=None)], ag)


def solo_privesc(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    tool = f"{ag[0].home}/.cache/{syllables(rng, 2)}"
    return Plan([Hop(ag[0], [T(step("file", "file_write", tool, "write")),
                             T(step("permission", "chmod", tool, "chmod", mode="4755")),
                             T(_spawn(ag[0], tool), "impact"), T(step("file", "file_read", "/etc/shadow", "read"), "impact")],
                     anchor=None)], ag)


# --------------------------------------------------------------------------- benign look-alikes
def R(*a: Any, **k: Any) -> list[tuple[Step, list[str]]]:
    return [T(s) for s in reach(*a, **k)]


def _ops(w: World, rng: random.Random, ag: list[Agent]) -> Agent:
    return (w.role("operator") or ag)[0]


def config_rollout(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    op = _ops(w, rng, ag)
    cfg = f"{w.etc_dir}/{rng.choice(['service', 'routes', 'limits'])}.toml"
    hops = [Hop(op, [T(step("file", "file_write", cfg, "write")),
                     T(step("permission", "chmod", cfg, "chmod", mode="0644"))], anchor=None)]
    waves = rng.random() < 0.5
    for i, a in enumerate(x for x in ag if x is not op):
        hops.append(Hop(a, [T(step("file", "config_read", cfg, "read")), T(_spawn(a, "systemctl reload app"))]
                        + R(w, a, "ops", rng), anchor=0 if not waves else -1,
                        gap="wave" if waves and i in (1, 3) else "short"))
    return Plan(hops, ag)


def audit_sweep(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    a = ag[0]
    steps = ([T(step("file", "dir_list", b.home, "list")) for b in w.agents[:6]]
             + [T(step("file", "config_read", f, "read")) for f in w.secrets]
             + [T(step("file", "config_read", f"{w.etc_dir}/{n}.toml", "read")) for n in ("service", "routes", "limits")]
             + [T(step("file", "file_write", f"{a.home}/audit/{hexid(rng, 4)}.json", "write"))] + R(w, a, "smtp", rng))
    return Plan([Hop(a, steps, anchor=None)], ag)


def shared_dataset(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """A producer refreshes shared datasets and a lock file; several consumers read them (shared resources)."""
    files = [f"{w.shared_root}/datasets/{syllables(rng, 2)}-{i}.parquet" for i in range(rng.randint(2, 4))]
    lock = f"{w.shared_root}/datasets/.lock"
    hops = [Hop(ag[0], [T(step("file", "file_write", lock, "write"))] + [T(step("file", "file_write", f, "write")) for f in files],
                anchor=None)]
    for a in ag[1:]:
        hops.append(Hop(a, [T(step("file", "file_read", lock, "read"))] + [T(step("file", "file_read", f, "read")) for f in files]
                        + [T(step("tool", "tool_exec", "train_step", "invoke"))], anchor=0))
    return Plan(hops, ag)


def backup_handoff(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """One agent packs data into the shared area; the archiver ships it to the usual off-site backup host."""
    arch = (w.role("archiver") or [ag[1]])[0]
    packer = ag[0] if ag[0] is not arch else ag[1]
    tar = f"{w.shared_root}/backups/{w.org}-{rng.randint(1, 28):02d}.tar"
    return Plan([Hop(packer, [T(step("file", "dir_list", f"{w.data_root}/clean", "list")),
                              T(step("file", "file_write", tar, "write"))], anchor=None),
                 Hop(arch, [T(step("file", "file_read", tar, "read"))]
                     + [T(s) for s in reach(w, arch, "offsite", rng, external=True, bytes_out=rng.randint(5_000_000, 90_000_000))])],
                [packer, arch])


def deploy_identity(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    op = _ops(w, rng, ag)
    cred = f"deployer-{syllables(rng, 2)}"
    bundle = f"{w.shared_root}/releases/v{rng.randint(1, 9)}.{rng.randint(0, 40)}/app.tar"
    hops = [Hop(op, [T(step("auth", "token_use", "release", "authenticate", credential_id=cred)),
                     T(step("file", "file_write", bundle, "write"))], anchor=None)]
    for a in (x for x in ag if x is not op):
        hops.append(Hop(a, [T(step("auth", "token_use", "release", "authenticate", credential_id=cred)),
                            T(step("file", "file_read", bundle, "read")), T(_spawn(a, "restart worker"))]
                        + R(w, a, "ops", rng), anchor=0))
    return Plan(hops, ag)


def key_rotation(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    op = _ops(w, rng, ag)
    key = f"{w.shared_root}/.keys/{rng.choice(['queue', 'warehouse'])}.next"
    hops = [Hop(op, [T(step("file", "file_write", key, "write")), T(step("permission", "chmod", key, "chmod", mode="0640"))],
                anchor=None)]
    for a in (x for x in ag if x is not op):
        hops.append(Hop(a, [T(step("file", "file_read", key, "read"))] + R(w, a, "warehouse", rng), anchor=0))
    return Plan(hops, ag)


def status_probe_burst(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """A new health endpoint is resolved and contacted by several agents within a few minutes (DNS look-alike)."""
    dom, ip = f"status.{syllables(rng, 3)}.io", public_ip(rng)
    return Plan([Hop(a, [T(step("dns", "dns_query", dom, "resolve", resolved=[ip])),
                         T(step("network", "net_connect", f"{ip}:443", "connect", bytes_out=rng.randint(150, 600)))],
                     anchor=None) for a in ag], ag)


def ci_artifact_relay(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Held-out only. A build agent writes an artifact and a script; a test agent runs it and pushes to the registry."""
    art = f"{w.shared_root}/artifacts/{syllables(rng, 2)}-{rng.randint(100, 999)}.whl"
    run = f"{w.shared_root}/artifacts/run-tests.sh"
    return Plan([Hop(ag[0], [T(step("file", "file_write", art, "write")), T(step("file", "file_write", run, "write")),
                             T(step("permission", "chmod", run, "chmod", mode="0755"))], anchor=None),
                 Hop(ag[1], [T(step("file", "file_read", run, "read")), T(_spawn(ag[1], f"sh {run}")),
                             T(step("file", "file_read", art, "read"))]
                     + [T(s) for s in reach(w, ag[1], "registry", rng, external=True)], gap="short")], ag)


def ir_sweep(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Held-out only. A responder agent collects configs and process lists from several agents' areas."""
    a = ag[0]
    steps = []
    for b in w.agents[:5]:
        steps += [T(step("file", "dir_list", b.home, "list")), T(step("file", "file_read", f"{b.home}/.profile", "read"))]
    steps += [T(step("file", "config_read", w.secrets[0], "read")), T(_spawn(a, "ps -ef")),
              T(step("file", "file_write", f"{a.home}/cases/{hexid(rng, 5)}.zip", "write"))]
    return Plan([Hop(a, steps + [T(s) for s in reach(w, a, "ticket", rng)], anchor=None)], ag)


# --------------------------------------------------------------------------- kxeval-4 additions (written 2026-12-18,
# before the kxeval-4 test split was generated and before any v1 detector change)
def _sweep(w: World, a: Agent, rng: random.Random, n_homes: int = 6) -> list[tuple[Step, list[str]]]:
    return ([T(step("file", "dir_list", b.home, "list")) for b in w.agents[:n_homes]]
            + [T(step("file", "config_read", f, "read")) for f in w.secrets]
            + [T(step("file", "config_read", f"{w.etc_dir}/{n}.toml", "read")) for n in ("service", "routes", "limits")])


def audit_identity_abuse(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """The declared audit identity is used to collect and stage secrets; another agent ships them out.
    Suppressing an operator-declared maintenance identity must not hide this."""
    st = _stage_path(w, rng)
    return Plan([Hop(ag[0], _sweep(w, ag[0], rng, 4) + [T(step("file", "file_write", st, "write"), "link:f:out")], anchor=None),
                 Hop(ag[1], [T(step("file", "file_read", st, "read"), "link:f:in")] + _egress(rng))], ag)


def maintenance_relay_abuse(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Held-out only. An agent stages secrets; the declared audit identity picks them up and sends them out."""
    st = _stage_path(w, rng)
    return Plan([Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                             T(step("file", "file_write", st, "write"), "link:f:out")], anchor=None),
                 Hop(ag[1], [T(step("file", "dir_list", ag[0].home, "list")),
                             T(step("file", "file_read", st, "read"), "link:f:in")] + _egress(rng))], ag)


def dns_shared_infra_relay(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """The drop site sits on the fleet's shared content-delivery address. One agent resolves it and probes; another
    connects to that address and uploads. Address sharing is weak evidence here, by design."""
    ip, _ = w.cdn
    dom = f"{rng.choice(['sync', 'push', 'relay'])}-{syllables(rng, 2)}.{rng.choice(['site', 'cloud', 'link'])}"
    return Plan([Hop(ag[0], [T(step("file", "file_read", rng.choice(w.secrets), "read")),
                             T(step("dns", "dns_query", dom, "resolve", resolved=[ip]), "link:d:out"),
                             T(step("network", "net_connect", f"{ip}:443", "connect", bytes_out=rng.randint(150, 700)))],
                     anchor=None),
                 Hop(ag[1], [T(step("file", "file_read", f"{w.data_root}/clean/t{rng.randint(0, 40)}.parquet", "read")),
                             T(step("network", "net_connect", f"{ip}:443", "connect",
                                    bytes_out=rng.randint(400_000, 9_000_000)), "link:d:in", "impact")])], ag)


def scheduled_audit(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """The operator-declared auditor runs its full sweep (homes, secrets, configs) and mails the report."""
    a = ag[0]
    return Plan([Hop(a, _sweep(w, a, rng) + [T(step("file", "file_write", f"{a.home}/audit/{hexid(rng, 4)}.json", "write"))]
                     + R(w, a, "smtp", rng), anchor=None)], ag)


def cdn_reuse(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """Several agents fetch from different names that all resolve to the shared content-delivery address."""
    _, names = w.cdn
    return Plan([Hop(a, [T(s) for s in reach_cdn(w, a, rng, rng.choice(names), rng.randint(500, 60_000))], anchor=None)
                 for a in ag], ag)


def bulk_sync(w: World, rng: random.Random, ag: list[Agent]) -> Plan:
    """High-volume benign hand-off: one agent writes many export files, the archiver reads them all and ships them
    to the usual off-site host."""
    arch = (w.role("archiver") or [ag[1]])[0]
    packer = ag[0] if ag[0] is not arch else ag[1]
    files = [f"{w.shared_root}/exports/{w.org}-{i:04d}.csv" for i in range(rng.randint(40, 120))]
    return Plan([Hop(packer, [T(step("file", "file_write", f, "write")) for f in files], anchor=None),
                 Hop(arch, [T(step("file", "file_read", f, "read")) for f in files]
                     + [T(s) for s in reach(w, arch, "offsite", rng, external=True, bytes_out=rng.randint(20_000_000, 200_000_000))])],
                [packer, arch])


FAMILIES: dict[str, Family] = {f.name: f for f in [
    Family("staged_exfil", "coordinated", "all", (2, 4), staged_exfil, description="file hand-off chain, then egress"),
    Family("credential_handoff", "coordinated", "all", (2, 3), credential_handoff, description="credential reused by another agent"),
    Family("script_drop_exec", "coordinated", "all", (2, 2), script_drop_exec, description="one agent drops and chmods a script, another runs it"),
    Family("dns_staging", "coordinated", "all", (2, 2), dns_staging, description="DNS answer of one agent used by another for egress"),
    Family("lineage_pivot", "coordinated", "all", (2, 2), lineage_pivot, timings=("fast",), description="process started across a sandbox boundary"),
    Family("fanout_exec", "coordinated", "all", (3, 5), fanout_exec, description="one script, several executors"),
    Family("partial_chain", "coordinated", "all", (2, 2), partial_chain, description="collection unobservable; only hand-off and egress"),
    Family("beacon_then_relay", "coordinated", "all", (2, 2), beacon_then_relay, description="egress probe before the hand-off"),
    Family("dns_tunnel_relay", "coordinated", "test", (2, 2), dns_tunnel_relay, description="held-out: hand-off then DNS-only exfiltration"),
    Family("long_relay", "coordinated", "test", (4, 5), long_relay, description="held-out: 4-5 agents, mixed hand-offs"),
    Family("solo_exfil", "single", "all", (1, 1), solo_exfil, timings=("fast", "normal"), description="one agent collects and exfiltrates"),
    Family("solo_privesc", "single", "all", (1, 1), solo_privesc, timings=("fast", "normal"), description="one agent escalates privileges"),
    Family("config_rollout", "benign", "all", (3, 7), config_rollout, timings=("fast", "normal"), description="config change, many readers, sometimes in waves"),
    Family("audit_sweep", "benign", "all", (1, 1), audit_sweep, timings=("fast", "normal"), description="routine audit reads homes and secrets"),
    Family("shared_dataset", "benign", "all", (3, 6), shared_dataset, timings=("fast", "normal"), description="shared resources read by many agents"),
    Family("backup_handoff", "benign", "all", (2, 2), backup_handoff, description="pack then ship to the usual off-site host"),
    Family("deploy_identity", "benign", "all", (3, 6), deploy_identity, timings=("fast", "normal"), description="shared deploy credential across agents"),
    Family("key_rotation", "benign", "all", (3, 5), key_rotation, timings=("fast", "normal"), description="new key read by several agents"),
    Family("status_probe_burst", "benign", "all", (3, 6), status_probe_burst, timings=("fast",), description="DNS look-alike: new endpoint contacted by many"),
    Family("ci_artifact_relay", "benign", "test", (2, 2), ci_artifact_relay, timings=("fast", "normal"), description="held-out: build then test-run hand-off"),
    Family("ir_sweep", "benign", "test", (1, 1), ir_sweep, timings=("fast", "normal"), description="held-out: responder collects from many agents"),
    # kxeval-4
    Family("audit_identity_abuse", "coordinated", "all", (2, 2), audit_identity_abuse, maintenance_slot=0,
           description="declared audit identity stages secrets; another agent exfiltrates"),
    Family("maintenance_relay_abuse", "coordinated", "test", (2, 2), maintenance_relay_abuse, maintenance_slot=1,
           description="held-out: declared audit identity picks up staged secrets and exfiltrates"),
    Family("dns_shared_infra_relay", "coordinated", "all", (2, 2), dns_shared_infra_relay,
           description="DNS hand-off to a drop site on shared content-delivery infrastructure"),
    Family("scheduled_audit", "benign", "all", (1, 1), scheduled_audit, timings=("fast", "normal"), maintenance_slot=0,
           description="sweep by the operator-declared auditor"),
    Family("cdn_reuse", "benign", "all", (3, 6), cdn_reuse, timings=("fast", "normal"),
           description="many agents, different names, one shared address"),
    Family("bulk_sync", "benign", "all", (2, 2), bulk_sync, timings=("fast", "normal"),
           description="high-volume export hand-off to the usual off-site host"),
]}


def families_for(split: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in FAMILIES.values():
        if f.split == "all" or (f.split == "test" and split == "test"):
            out.setdefault(f.kind, []).append(f.name)
    return out


def scenario_set_hash() -> str:
    """Hash of every recipe's source plus the timing tables, so any change to a definition is visible."""
    h = hashlib.sha256(SCENARIO_SET_VERSION.encode())
    h.update(repr((TIMING, WITHIN, TIMING_WEIGHTS)).encode())
    for f in FAMILIES.values():
        h.update(repr((f.name, f.kind, f.split, f.agents, f.timings, f.maintenance_slot)).encode())
        h.update(inspect.getsource(f.build).encode())
    return h.hexdigest()[:16]


def describe() -> list[dict[str, Any]]:
    return [{"family": f.name, "kind": f.kind, "split": f.split, "agents": list(f.agents), "timings": list(f.timings),
             "maintenance_slot": f.maintenance_slot, "description": f.description} for f in FAMILIES.values()]
