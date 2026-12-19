"""Normalisation: many source formats in, one `Event` out.

Responsibilities: per-source adapters, validation, UTC timestamps, duplicate
detection, signature verification and per-collector sequence-gap detection
(missing telemetry). The correlation engine only ever sees `Event`.
"""

from __future__ import annotations

import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import ValidationError

from . import integrity
from .schema import Category, Event, Integrity
from .sequence import SequenceLedger

Adapter = Callable[[dict[str, Any]], dict[str, Any]]

MAX_FUTURE_SKEW_S = 300.0
DEDUP_MEMORY = 50_000


def _parse_ts(v: Any) -> datetime:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, (int, float)):
        # Docker reports nanoseconds; accept s, ms, ns.
        x = float(v)
        if x > 1e17:
            x /= 1e9
        elif x > 1e12:
            x /= 1e3
        return datetime.fromtimestamp(x, tz=timezone.utc)
    if isinstance(v, str):
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    raise ValueError(f"unsupported timestamp {v!r}")


def native_adapter(raw: dict[str, Any]) -> dict[str, Any]:
    """Kausalyx native format (simulator and audit-hook collector)."""
    return {k: v for k, v in raw.items() if k != integrity.SIGNATURE_FIELD}


def docker_adapter(raw: dict[str, Any]) -> dict[str, Any]:
    """`docker events --format '{{json .}}'` container lifecycle records."""
    actor = raw.get("Actor", {}) or {}
    attrs = actor.get("Attributes", {}) or {}
    cid = str(actor.get("ID", "unknown"))[:12]
    return {
        "event_id": f"docker-{cid}-{raw.get('timeNano', raw.get('time'))}-{raw.get('Action')}",
        "timestamp": raw.get("timeNano", raw.get("time")),
        "agent_id": attrs.get("kausalyx.agent", "unattributed"),
        "workload_id": attrs.get("name", cid),
        "sandbox_id": attrs.get("kausalyx.sandbox", cid),
        "host_id": attrs.get("kausalyx.host", "docker-host"),
        "category": "container",
        "event_type": f"container_{raw.get('Action', 'unknown')}".split(":")[0][:64],
        "resource": attrs.get("image", ""),
        "action": str(raw.get("Action", "unknown")).split(":")[0][:64],
        "expected_policy": "unspecified",
        "observed": f"container {raw.get('Action')} image={attrs.get('image', '?')}",
        "source": "docker-events",
        "metadata": {"container_id": cid},
    }


ADAPTERS: dict[str, Adapter] = {"native": native_adapter, "docker": docker_adapter}


@dataclass
class NormaliseResult:
    event: Event | None
    status: str  # accepted | duplicate | rejected
    reason: str = ""
    derived: list[Event] = field(default_factory=list)  # e.g. telemetry-gap meta events
    content_hash: str | None = None


class Normaliser:
    def __init__(self, collector_keys: dict[str, bytes] | None = None, allow_replay: bool = False,
                 known: Callable[[str, str], str | None] | None = None, max_age_s: float | None = None):
        self.collector_keys = collector_keys or {}
        self.allow_replay = allow_replay
        # v1: events older than this are refused (live ingest only; None disables). A captured stream cannot be
        # replayed weeks later, and retention never has to accept events older than it keeps.
        self.max_age_s = max_age_s
        # Optional authoritative duplicate check (the service passes a lookup against stored events), used when
        # the bounded in-memory memory below does not know an id or content hash.
        self.known = known
        self._seen_ids: OrderedDict[str, None] = OrderedDict()
        self._seen_hashes: OrderedDict[str, None] = OrderedDict()
        self.sequences = SequenceLedger()  # outstanding numbers per stream; late arrivals fill them

    def _remember(self, store: OrderedDict[str, None], key: str) -> None:
        store[key] = None
        if len(store) > DEDUP_MEMORY:
            store.popitem(last=False)

    def normalise(self, raw: dict[str, Any], fmt: str = "native", simulated: bool = False) -> NormaliseResult:
        adapter = ADAPTERS.get(fmt)
        if adapter is None:
            return NormaliseResult(None, "rejected", f"unknown format {fmt}")
        if not isinstance(raw, dict):
            return NormaliseResult(None, "rejected", "event must be an object")
        try:
            data = adapter(raw)
            data["timestamp"] = _parse_ts(data.get("timestamp"))
            data.setdefault("event_id", f"evt-{uuid.uuid4().hex[:16]}")
            data.setdefault("metadata", {})
            data.pop("integrity", None)  # never trusted from the wire
            data.pop("simulated", None)
        except (ValueError, TypeError, AttributeError) as exc:
            return NormaliseResult(None, "rejected", f"adapter: {exc}")

        source = str(data.get("source", ""))
        key = self.collector_keys.get(source)
        if key is not None:
            state = Integrity.VERIFIED if integrity.verify(raw, key) else Integrity.INVALID
        else:
            state = Integrity.UNSIGNED

        try:
            event = Event(**data, integrity=state, simulated=simulated)
        except ValidationError as exc:
            first = exc.errors()[0]
            return NormaliseResult(None, "rejected", f"{'.'.join(map(str, first['loc']))}: {first['msg']}")

        if not self.allow_replay:
            skew = event.ts - datetime.now(timezone.utc).timestamp()
            if skew > MAX_FUTURE_SKEW_S:
                return NormaliseResult(None, "rejected", f"timestamp {skew:.0f}s in the future")
            if self.max_age_s is not None and -skew > self.max_age_s:
                return NormaliseResult(None, "rejected", f"timestamp {-skew:.0f}s old; events older than "
                                                         f"{self.max_age_s:.0f}s are refused (KX_MAX_EVENT_AGE_S)")

        if event.event_id in self._seen_ids:
            return NormaliseResult(None, "duplicate", "event_id already ingested")
        h = integrity.content_hash(data | {"timestamp": event.timestamp.isoformat()})
        if h in self._seen_hashes:
            return NormaliseResult(None, "duplicate", "identical content already ingested")
        if self.known is not None and (why := self.known(event.event_id, h)):
            return NormaliseResult(None, "duplicate", why)
        derived = self._sequence_check(event, simulated)
        if derived is None:
            return NormaliseResult(None, "rejected", "sequence number already seen for this signed collector stream "
                                                     "under a different event id (replay)")
        self._remember(self._seen_ids, event.event_id)
        self._remember(self._seen_hashes, h)
        return NormaliseResult(event, "accepted", derived=derived, content_hash=h)

    def _sequence_check(self, event: Event, simulated: bool) -> list[Event] | None:
        """Collectors number their events; a jump means telemetry was lost.

        Returns None to refuse a replay: a signature-verified event whose sequence number was already used on
        its stream (and is not an outstanding gap being filled late). The same event re-sent by a collector
        after a failed POST keeps its event id and is caught earlier as a duplicate; a verified record with a
        fresh id and a used number can only be a captured record replayed with a new id."""
        seq = event.metadata.get("seq")
        instance = event.metadata.get("collector_instance")
        if not isinstance(seq, int) or not instance:
            return []
        stream = f"{event.source}/{instance}"
        last = self.sequences.streams[stream].high if stream in self.sequences.streams else None
        kind, missing = self.sequences.observe(stream, seq)
        if kind == "stale" and event.integrity == Integrity.VERIFIED:
            return None
        if kind != "gap":
            return []  # in order, a late event filling a reported gap, or a stale number
        return [
            Event(
                event_id=f"gap-{uuid.uuid4().hex[:12]}",
                timestamp=event.timestamp,
                agent_id=event.agent_id,
                workload_id=event.workload_id,
                sandbox_id=event.sandbox_id,
                host_id=event.host_id,
                category=Category.COLLECTOR,
                event_type="telemetry_gap",
                resource=stream,
                action="gap_detected",
                observed=f"{missing} event(s) not yet received between seq {last} and {seq} "
                         "(may still arrive late; the collector health view shows how many were later filled)",
                source="kausalyx-normaliser",
                metadata={"missing": missing, "from_seq": last, "to_seq": seq, "stream": stream},
                simulated=simulated,
            )
        ]
