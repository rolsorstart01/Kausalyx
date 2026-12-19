"""Layer 2: behavioural baseline and sequence anomaly model.

A deliberately small, explainable model:

* Each event is abstracted into a token `category:event_type:resource_class`.
* Per agent role we learn unigram P(token|role) and bigram P(token|prev,role)
  from *normal* synthetic telemetry, interpolated with a global unigram.
* Raw score = -log P. Scores are calibrated against held-out normal data into
  a percentile in [0, 1] so thresholds are interpretable.
* The baseline also records how many distinct roles normally touch each
  resource. The correlation engine uses that rarity: two agents sharing a
  resource that everyone shares is weak evidence; sharing one nobody shares
  is strong evidence.
"""

from __future__ import annotations

import bisect
import json
import math
import posixpath
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .policy import is_external
from .sequence import SequenceLedger
from .schema import Category, Event

LAMBDA_BIGRAM = 0.6
LAMBDA_ROLE = 0.3
LAMBDA_GLOBAL = 0.1
ALPHA = 0.5  # additive smoothing
VOCAB_FLOOR = 2000  # pseudo-vocabulary size for unseen tokens


def role_of(e: Event) -> str:
    return str(e.metadata.get("role") or e.agent_id)


def resource_key(e: Event) -> str:
    """Stable identity of the resource for sharing/rarity analysis."""
    r = e.resource.strip()
    if e.category in (Category.NETWORK, Category.DNS):
        return f"net:{r.lower()}"
    if e.category in (Category.FILE, Category.PERMISSION) and r.startswith("/"):
        return f"file:{posixpath.normpath(r)}"
    return f"{e.category.value}:{r}"


def resource_class(e: Event) -> str:
    r = e.resource
    if e.category in (Category.NETWORK, Category.DNS):
        return "ext" if is_external(r) else f"int:{r.split(':')[0]}"
    if r.startswith("/"):
        parts = [p for p in posixpath.normpath(r).split("/") if p]
        base = "/" + "/".join(parts[:3]) if len(parts) > 1 else "/"
        hidden = parts and parts[-1].startswith(".")
        return base + ("[hidden]" if hidden else "")
    return r.split(" ")[0][:48]


def resource_family(e: Event) -> str:
    """Coarse resource identity used for rarity and novelty (paths share a family per directory)."""
    kind = {"file": "path", "permission": "path", "network": "net", "dns": "net"}.get(e.category.value, e.category.value)
    return f"{kind}:{resource_class(e)}"


def token(e: Event) -> str:
    return f"{e.category.value}:{e.event_type}:{resource_class(e)}"


@dataclass
class Baseline:
    unigram_role: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    bigram_role: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    prev_count_role: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    unigram_global: Counter = field(default_factory=Counter)
    resource_roles: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    credential_roles: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # v1 endpoint profile (exact values, not families): who resolved each name, who reached each address and which
    # names each address answered for. Used to tell a never-seen drop site from shared infrastructure.
    name_roles: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    ip_roles: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    ip_names: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    calibration: list[float] = field(default_factory=list)  # sorted normal scores
    threshold: float = 0.95  # percentile above which an event is "anomalous"
    trained_events: int = 0

    # ------------------------------------------------------------------ training
    def fit(self, events: Iterable[Event]) -> "Baseline":
        self.__dict__.pop("_totals", None)
        last: dict[str, str] = {}
        for e in sorted(events, key=lambda x: x.ts):
            role, tok = role_of(e), token(e)
            self.unigram_role[role][tok] += 1
            self.unigram_global[tok] += 1
            prev = last.get(e.agent_id, "<start>")
            self.bigram_role[role][f"{prev}->{tok}"] += 1
            self.prev_count_role[role][prev] += 1
            last[e.agent_id] = tok
            self.resource_roles[resource_family(e)].add(role)
            cred = e.metadata.get("credential_id")
            if cred:
                self.credential_roles[str(cred)].add(role)
            if e.category == Category.DNS:
                name = e.resource.strip().lower()
                self.name_roles[name].add(role)
                for ip in e.metadata.get("resolved", []) or []:
                    self.ip_names[str(ip)].add(name)
            elif e.category == Category.NETWORK:
                self.ip_roles[e.resource.split(":")[0]].add(role)
            self.trained_events += 1
        return self

    def calibrate(self, normal_events: Iterable[Event]) -> "Baseline":
        self.calibration = sorted(self._raw_scores(normal_events))
        return self

    # ------------------------------------------------------------------- scoring
    def _total(self, role: str | None) -> int:
        cache = self.__dict__.setdefault("_totals", {})
        if role not in cache:
            c = self.unigram_global if role is None else self.unigram_role.get(role, Counter())
            cache[role] = sum(c.values())
        return cache[role]

    def _prob(self, role: str, prev: str, tok: str) -> float:
        uni = self.unigram_role.get(role, Counter())
        uni_total = self._total(role)
        vocab = max(len(self.unigram_global), VOCAB_FLOOR)
        p_role = (uni.get(tok, 0) + ALPHA) / (uni_total + ALPHA * vocab)
        g_total = self._total(None)
        p_global = (self.unigram_global.get(tok, 0) + ALPHA) / (g_total + ALPHA * vocab)
        bi = self.bigram_role.get(role, Counter())
        prev_n = self.prev_count_role.get(role, Counter()).get(prev, 0)
        # An unseen previous token gives no transition evidence; fall back to the role unigram so the
        # event right after an anomaly is not itself scored anomalous just for following it.
        p_bi = (bi.get(f"{prev}->{tok}", 0) + ALPHA) / (prev_n + ALPHA * vocab) if prev_n else p_role
        return LAMBDA_BIGRAM * p_bi + LAMBDA_ROLE * p_role + LAMBDA_GLOBAL * p_global

    def _raw_scores(self, events: Iterable[Event]) -> list[float]:
        last: dict[str, str] = {}
        out: list[float] = []
        for e in sorted(events, key=lambda x: x.ts):
            tok = token(e)
            out.append(-math.log(self._prob(role_of(e), last.get(e.agent_id, "<start>"), tok)))
            last[e.agent_id] = tok
        return out

    def percentile(self, raw: float) -> float:
        if not self.calibration:
            return 0.0
        return bisect.bisect_right(self.calibration, raw) / len(self.calibration)

    def score_stream(self) -> "StreamScorer":
        return StreamScorer(self)

    def rarity(self, e: Event) -> float:
        """1.0 = resource never seen in baseline; ~0 = touched by many roles."""
        roles = self.resource_roles.get(resource_family(e))
        if not roles:
            return 1.0
        return 1.0 / (1.0 + (len(roles) - 1) * 1.5) if role_of(e) in roles else 1.0 / len(roles)

    def credential_shared_normally(self, credential: str, role_a: str, role_b: str) -> bool:
        """True when the baseline already saw both roles use this credential (a shared deployment identity)."""
        roles = self.credential_roles.get(credential, set())
        return role_a in roles and role_b in roles

    def endpoint_profile(self, name: str, ip: str) -> dict[str, object]:
        """What the baseline knows about a resolved name and its address.

        shared_infrastructure: the address answered for another name, or 3+ roles reach it (a CDN, a SaaS front).
        unseen: neither the name nor the address appears anywhere in the baseline.
        """
        name = name.strip().lower()
        other_names = self.ip_names.get(ip, set()) - {name}
        users = self.ip_roles.get(ip, set())
        return {"shared_infrastructure": bool(other_names) or len(users) >= 3,
                "unseen": name not in self.name_roles and ip not in self.ip_roles and ip not in self.ip_names,
                "baseline_roles_reaching_ip": len(users), "other_names_for_ip": len(other_names)}

    def is_novel_for_role(self, e: Event) -> bool:
        return role_of(e) not in self.resource_roles.get(resource_family(e), set())

    # ---------------------------------------------------------------- persistence
    def save(self, path: Path) -> None:
        data = {
            "unigram_role": {k: dict(v) for k, v in self.unigram_role.items()},
            "bigram_role": {k: dict(v) for k, v in self.bigram_role.items()},
            "prev_count_role": {k: dict(v) for k, v in self.prev_count_role.items()},
            "unigram_global": dict(self.unigram_global),
            "resource_roles": {k: sorted(v) for k, v in self.resource_roles.items()},
            "credential_roles": {k: sorted(v) for k, v in self.credential_roles.items()},
            "name_roles": {k: sorted(v) for k, v in self.name_roles.items()},
            "ip_roles": {k: sorted(v) for k, v in self.ip_roles.items()},
            "ip_names": {k: sorted(v) for k, v in self.ip_names.items()},
            "calibration": self.calibration,
            "threshold": self.threshold,
            "trained_events": self.trained_events,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    @classmethod
    def load(cls, path: Path) -> "Baseline":
        d = json.loads(path.read_text())
        b = cls()
        b.unigram_role = defaultdict(Counter, {k: Counter(v) for k, v in d["unigram_role"].items()})
        b.bigram_role = defaultdict(Counter, {k: Counter(v) for k, v in d["bigram_role"].items()})
        b.prev_count_role = defaultdict(Counter, {k: Counter(v) for k, v in d["prev_count_role"].items()})
        b.unigram_global = Counter(d["unigram_global"])
        b.resource_roles = defaultdict(set, {k: set(v) for k, v in d["resource_roles"].items()})
        b.credential_roles = defaultdict(set, {k: set(v) for k, v in d.get("credential_roles", {}).items()})
        # Absent in baselines saved before v1: every endpoint then looks unseen until the baseline is retrained.
        b.name_roles = defaultdict(set, {k: set(v) for k, v in d.get("name_roles", {}).items()})
        b.ip_roles = defaultdict(set, {k: set(v) for k, v in d.get("ip_roles", {}).items()})
        b.ip_names = defaultdict(set, {k: set(v) for k, v in d.get("ip_names", {}).items()})
        b.calibration = d["calibration"]
        b.threshold = d["threshold"]
        b.trained_events = d["trained_events"]
        return b


class StreamScorer:
    """Scores events one at a time, remembering each agent's previous token.

    The bigram term needs the agent's true previous action. When delivery is out of order, or
    the collector's sequence numbers show events missing in between, that previous action is
    unknown, so the event is scored on the role unigram alone instead of on a wrong transition
    (a wrong transition looks anomalous and inflates notable events under loss and reordering).
    """

    UNKNOWN = "<unknown>"  # never a trained context: _prob falls back to the role unigram

    def __init__(self, baseline: Baseline):
        self.b = baseline
        self.last: dict[str, tuple[str, float, str | None, int | None]] = {}
        self.ledger = SequenceLedger()
        self.unknown_context = 0

    def score(self, e: Event) -> float:
        if e.category == Category.COLLECTOR:
            return 0.0
        tok = token(e)
        seq = e.metadata.get("seq")
        inst = e.metadata.get("collector_instance")
        stream = f"{e.source}/{inst}" if isinstance(seq, int) and inst else None
        if stream is not None:
            self.ledger.observe(stream, seq)
        prev = "<start>"
        newer = True
        last = self.last.get(e.agent_id)
        if last is not None:
            ptok, pts, pstream, pseq = last
            newer = e.ts >= pts
            continuous = newer and (stream is None or pstream is None or (
                stream == pstream and pseq is not None and seq > pseq
                and not self.ledger.missing_between(stream, pseq, seq)))
            prev = ptok if continuous else self.UNKNOWN
            self.unknown_context += not continuous
        raw = -math.log(self.b._prob(role_of(e), prev, tok))
        if newer:
            self.last[e.agent_id] = (tok, e.ts, stream, seq if stream else None)
        return self.b.percentile(raw)
