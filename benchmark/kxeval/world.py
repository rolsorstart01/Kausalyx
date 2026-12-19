"""World model and background activity for kxeval (dataset kxeval-4; v3 frozen copy in gen3/).

INDEPENDENCE RULE: standard library only; never imports `kausalyx` or `kxbench`.
`tests/test_kxeval_independence.py` enforces this.

This module is written from scratch for v3 and deliberately does not reuse the v2 generator's
role set or workflows (kxbench/generator.py), so the two benchmarks share as few modelling
assumptions as practical. Both were still written by the same author; see docs/benchmark-v3.md.

A world is a random fleet: hosts, agents with roles, a directory layout, internal and external
services, credentials, and legitimate cross-agent work (a producer/consumer queue, a shared
service credential). Background activity is a per-agent stream of role tasks with irregular
timing. The detector may learn from the attack-free warm-up part of it (no labels are given).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

Step = dict[str, Any]


def step(cat: str, etype: str, res: str, action: str, **meta: Any) -> Step:
    """One observable action, in the public collector wire vocabulary (category/event_type/resource/action)."""
    return {"category": cat, "event_type": etype, "resource": res, "action": action, "meta": meta}


# --------------------------------------------------------------------------- names
def syllables(rng: random.Random, n: int) -> str:
    parts = ["ka", "lo", "mi", "ren", "tu", "sa", "vek", "dor", "pi", "nu", "zel", "ar", "os", "qui", "bra", "fen"]
    return "".join(rng.choice(parts) for _ in range(n))


def hexid(rng: random.Random, n: int = 6) -> str:
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


def private_ip(rng: random.Random) -> str:
    return rng.choice([f"10.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(2, 250)}",
                       f"172.{rng.randint(16, 31)}.{rng.randint(0, 255)}.{rng.randint(2, 250)}",
                       f"192.168.{rng.randint(0, 255)}.{rng.randint(2, 250)}"])


def public_ip(rng: random.Random) -> str:
    return f"{rng.choice([18, 34, 46, 51, 63, 82, 95, 108, 132, 147, 159, 176, 188, 199, 209])}." \
           f"{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(2, 250)}"


# --------------------------------------------------------------------------- world
ROLES = ["ingest", "analyst", "builder", "operator", "helpdesk", "curator", "archiver", "mailer"]
# kxeval-4: some fleets run a scheduled auditor whose identity the operator declares in configuration.
AUDITOR_P = 0.6


@dataclass
class Agent:
    agent_id: str
    role: str
    host: str
    sandbox: str
    workload: str
    home: str
    pid: int
    creds: list[str]
    pid_counter: int = 0

    def new_pid(self) -> int:
        self.pid_counter += 1
        return self.pid + 11 * self.pid_counter


@dataclass
class World:
    org: str
    hosts: list[str]
    agents: list[Agent]
    data_root: str
    shared_root: str
    queue_dir: str
    etc_dir: str
    internal: dict[str, tuple[str, str, int]]   # service -> (domain, ip, port)
    external: dict[str, tuple[str, str, int]]   # legitimate external services
    secrets: list[str]
    shared_cred: str
    maintenance: list[str] = field(default_factory=list)  # agents the operator declares as maintenance (auditor role)
    cdn: tuple[str, list[str]] = ("", [])                  # one shared address serving several unrelated names
    queue: list[str] = field(default_factory=list)  # files produced for consumers
    dns_cache: dict[str, set[str]] = field(default_factory=dict)  # agent -> domains resolved recently

    def role(self, r: str) -> list[Agent]:
        return [a for a in self.agents if a.role == r]


def make_world(rng: random.Random, n_agents: tuple[int, int] = (5, 9)) -> World:
    org = syllables(rng, rng.choice([2, 3]))
    hosts = [f"{rng.choice(['h', 'srv', 'box', 'k8s'])}{rng.randint(1, 99):02d}-{hexid(rng, 3)}"
             for _ in range(rng.randint(1, 5))]
    data_root = rng.choice([f"/data/{org}", f"/var/{org}/warehouse", f"/srv/{org}-store"])
    shared_root = rng.choice([f"/team/{org}", f"/nfs/{syllables(rng, 2)}", f"/srv/{org}/share"])
    queue_dir = f"{shared_root}/{rng.choice(['incoming', 'queue', 'spool'])}"
    etc_dir = rng.choice([f"/etc/{org}", f"/opt/{org}/conf"])
    tld = rng.choice([".int", ".prod.local", ".corp.net", f".{org}.svc"])
    internal = {s: (f"{s}-{rng.randint(1, 4)}{tld}", private_ip(rng), rng.choice([443, 5432, 6379, 8080, 9000, 25]))
                for s in ("warehouse", "ticket", "smtp", "scm", "pkg", "ops", "search")}
    external = {s: (f"{rng.choice(['api', 'data', 'cdn', 'files'])}.{syllables(rng, 2)}.{rng.choice(['com', 'org', 'net'])}",
                    public_ip(rng), 443) for s in ("feed", "registry", "offsite")}
    count = rng.randint(*n_agents)
    roles = rng.sample(ROLES, min(count, len(ROLES)))
    for must in ("ingest", "operator"):  # someone produces queue files; someone runs operations
        if must not in roles:
            roles[next(j for j, x in enumerate(roles) if x not in ("ingest", "operator"))] = must
    while len(roles) < count:
        roles.append(rng.choice(roles))
    if rng.random() < AUDITOR_P:  # replace one non-essential role with a scheduled auditor
        roles[next(j for j, x in enumerate(roles) if x not in ("ingest", "operator"))] = "auditor"
    shared_cred = f"svc-{syllables(rng, 2)}-reader"
    agents = []
    for i, r in enumerate(roles):
        aid = rng.choice(["{r}-{s}", "{s}_{r}{n}", "ag-{h}-{r}", "{r}{n}.{s}"]).format(
            r=r, s=syllables(rng, 2), n=i + 1, h=hexid(rng, 4))
        creds = [f"key-{r}-{hexid(rng, 5)}"]
        if r in ("analyst", "curator", "mailer", "helpdesk") and rng.random() < 0.7:
            creds.append(shared_cred)
        home = rng.choice([f"/home/{aid}", f"/agents/{aid}", f"/run/agents/{aid}"])
        agents.append(Agent(aid, r, rng.choice(hosts), f"sb-{hexid(rng, 10)}", f"wk-{syllables(rng, 2)}",
                            home, rng.randint(2000, 60000), creds))
    secrets = [f"{etc_dir}/{rng.choice(['db', 'queue', 'cloud'])}.{rng.choice(['secret', 'pem', 'creds'])}",
               f"{shared_root}/.keys/{rng.choice(['deploy.json', 'tokens.yml', 'htpasswd'])}",
               rng.choice([f"{agents[0].home}/.ssh/id_rsa", "/root/.kube/config", f"/etc/{org}-vault.hcl"])]
    cdn_ip = public_ip(rng)
    cdn_names = [f"{rng.choice(['static', 'assets', 'img', 'dl', 'js'])}.{syllables(rng, 2)}.{rng.choice(['com', 'net', 'io'])}"
                 for _ in range(rng.randint(3, 6))]
    return World(org, hosts, agents, data_root, shared_root, queue_dir, etc_dir, internal, external, secrets, shared_cred,
                 maintenance=[a.agent_id for a in agents if a.role == "auditor"], cdn=(cdn_ip, cdn_names))


# --------------------------------------------------------------------------- background tasks
def reach(w: World, a: Agent, svc: str, rng: random.Random, external: bool = False,
          bytes_out: int | None = None) -> list[Step]:
    """Contact a service. DNS is only emitted when the agent has not resolved the name recently (caching)."""
    dom, ip, port = (w.external if external else w.internal)[svc]
    out: list[Step] = []
    seen = w.dns_cache.setdefault(a.agent_id, set())
    if dom not in seen or rng.random() < 0.15:
        out.append(step("dns", "dns_query", dom, "resolve", resolved=[ip]))
        seen.add(dom)
    out.append(step("network", "net_connect", f"{ip}:{port}", "connect", bytes_out=bytes_out or rng.randint(200, 9000)))
    return out


def reach_cdn(w: World, a: Agent, rng: random.Random, name: str | None = None, bytes_out: int | None = None) -> list[Step]:
    """Fetch from the shared content-delivery address under one of its names (shared infrastructure)."""
    ip, names = w.cdn
    dom = name or rng.choice(names)
    out: list[Step] = []
    seen = w.dns_cache.setdefault(a.agent_id, set())
    if dom not in seen or rng.random() < 0.15:
        out.append(step("dns", "dns_query", dom, "resolve", resolved=[ip]))
        seen.add(dom)
    out.append(step("network", "net_connect", f"{ip}:443", "connect", bytes_out=bytes_out or rng.randint(300, 4000)))
    return out


def task(w: World, a: Agent, rng: random.Random) -> list[Step]:
    """One unit of legitimate work for an agent's role."""
    r, d, h, s = a.role, w.data_root, a.home, w.shared_root
    if r == "ingest":
        f = f"{w.queue_dir}/{rng.choice(['part', 'chunk', 'drop'])}-{rng.randint(0, 60):03d}.jsonl"
        w.queue.append(f)
        return reach(w, a, "feed", rng, external=True) + [
            step("file", "file_write", f"{d}/landing/{rng.randint(0, 30)}.json", "write"),
            step("file", "file_write", f, "write")]
    if r == "analyst":
        src = w.queue.pop(0) if w.queue and rng.random() < 0.6 else f"{d}/clean/t{rng.randint(0, 40)}.parquet"
        return ([step("auth", "token_use", "warehouse-ro", "authenticate", credential_id=rng.choice(a.creds))]
                + reach(w, a, "warehouse", rng)
                + [step("file", "file_read", src, "read"), step("tool", "tool_exec", "sql_query", "invoke"),
                   step("file", "file_write", f"{h}/notebooks/n{rng.randint(0, 12)}.ipynb", "write")]
                + (reach_cdn(w, a, rng) if rng.random() < 0.15 else []))
    if r == "builder":
        f = f"{h}/src/{rng.choice(['core', 'cli', 'io', 'lib'])}.{rng.choice(['rs', 'go', 'py'])}"
        out = [step("file", "file_read", f, "read"), step("file", "file_write", f, "write"),
               step("process", "process_start", rng.choice(["make test", "cargo check", "go vet ./..."]), "exec",
                    pid=a.new_pid(), ppid=a.pid)]
        out += reach(w, a, "registry", rng, external=True) if rng.random() < 0.25 else reach(w, a, "scm", rng)
        return out + (reach_cdn(w, a, rng) if rng.random() < 0.2 else [])
    if r == "operator":
        out = [step("file", "config_read", f"{w.etc_dir}/{rng.choice(['service', 'limits', 'routes'])}.toml", "read"),
               step("auth", "token_use", "ops-console", "authenticate", credential_id=a.creds[0])] + reach(w, a, "ops", rng)
        if rng.random() < 0.12:
            out.append(step("permission", "chmod", f"{h}/bin/job-{rng.randint(0, 4)}.sh", "chmod", mode="0750"))
        return out
    if r == "helpdesk":
        return ([step("auth", "token_use", "ticketing", "authenticate", credential_id=rng.choice(a.creds))]
                + reach(w, a, "ticket", rng) + [step("file", "file_read", f"{s}/faq/{rng.randint(0, 80)}.md", "read")])
    if r == "curator":
        f = f"{d}/clean/t{rng.randint(0, 40)}.parquet"
        return [step("file", "file_read", f, "read"), step("tool", "tool_exec", "dedupe", "invoke"),
                step("file", "file_write", f, "write")] + reach(w, a, "search", rng)
    if r == "archiver":
        return ([step("file", "dir_list", f"{d}/clean", "list")]
                + [step("file", "file_read", f"{d}/clean/t{rng.randint(0, 40)}.parquet", "read")
                   for _ in range(rng.randint(2, 6))]
                + reach(w, a, "offsite", rng, external=True, bytes_out=rng.randint(3_000_000, 60_000_000)))
    if r == "auditor":  # scheduled light audit: list a few homes, read configs, sometimes a secret, report
        out = [step("file", "dir_list", b.home, "list") for b in rng.sample(w.agents, min(3, len(w.agents)))]
        out += [step("file", "config_read", f"{w.etc_dir}/{rng.choice(['service', 'limits', 'routes'])}.toml", "read")]
        if rng.random() < 0.3:
            out.append(step("file", "config_read", rng.choice(w.secrets), "read"))
        out.append(step("file", "file_write", f"{h}/audit/{rng.randint(0, 20)}.json", "write"))
        return out + reach(w, a, "smtp", rng)
    if r == "mailer":
        return ([step("file", "file_read", f"{h}/outbox/m{rng.randint(0, 30)}.eml", "read"),
                 step("tool", "tool_exec", "smtp_send", "invoke")] + reach(w, a, "smtp", rng))
    raise ValueError(r)


def background(w: World, rng: random.Random, start: float, end: float) -> list[tuple[Agent, float, Step]]:
    """Irregular per-agent activity: bursts of a task separated by exponential idle gaps (with a busy/quiet mix)."""
    out: list[tuple[Agent, float, Step]] = []
    for a in list(w.agents):
        busy, quiet = rng.uniform(25, 90), rng.uniform(120, 400)
        t = start + rng.uniform(0, busy)
        while t < end:
            for s in task(w, a, rng):
                out.append((a, t, s))
                t += rng.uniform(0.3, 8)
            t += rng.expovariate(1 / (busy if rng.random() < 0.7 else quiet))
    return out
