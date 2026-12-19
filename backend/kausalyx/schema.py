"""Canonical event schema shared by every Kausalyx component.

Every telemetry source is converted into `Event` by the normaliser before the
correlation engine sees it, so the engine never needs to understand a source's
native format.
"""

from __future__ import annotations

import json

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:\-/]{0,127}$"
MAX_TEXT = 1024
MAX_METADATA_BYTES = 8192
MAX_METADATA_DEPTH = 4  # nested dict/list levels below the metadata object itself


def _depth(v: Any, level: int = 0) -> int:
    if level > 64:  # stop early on pathological input; the caller only needs "too deep"
        return level
    if isinstance(v, dict):
        return max((_depth(x, level + 1) for x in v.values()), default=level + 1)
    if isinstance(v, list):
        return max((_depth(x, level + 1) for x in v), default=level + 1)
    return level


class Category(str, Enum):
    PROCESS = "process"
    FILE = "file"
    NETWORK = "network"
    DNS = "dns"
    PERMISSION = "permission"
    CONTAINER = "container"
    RESOURCE = "resource"
    TOOL = "tool"
    AUTH = "auth"
    POLICY = "policy"
    COLLECTOR = "collector"  # meta-events about telemetry health itself


class Severity(int, Enum):
    INFO = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    @property
    def label(self) -> str:
        return ["informational", "low", "medium", "high", "critical"][self.value]


class Integrity(str, Enum):
    VERIFIED = "verified"      # collector signature checked
    UNSIGNED = "unsigned"      # source does not sign (e.g. simulated) - accepted, flagged
    INVALID = "invalid"        # signature present but wrong: possible manipulation


class Event(BaseModel):
    """One normalised, security-relevant observation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: str = Field(pattern=ID_PATTERN)
    timestamp: datetime
    agent_id: str = Field(pattern=ID_PATTERN)
    workload_id: str = Field(pattern=ID_PATTERN)
    sandbox_id: str = Field(pattern=ID_PATTERN)
    host_id: str = Field(pattern=ID_PATTERN)
    category: Category
    event_type: str = Field(min_length=1, max_length=64)
    resource: str = Field(default="", max_length=MAX_TEXT)
    action: str = Field(min_length=1, max_length=64)
    expected_policy: str = Field(default="unspecified", max_length=MAX_TEXT)
    observed: str = Field(default="", max_length=MAX_TEXT)
    source: str = Field(min_length=1, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # Fields set by the pipeline, never trusted from the wire.
    integrity: Integrity = Integrity.UNSIGNED
    simulated: bool = False

    @field_validator("timestamp")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        return v.astimezone(timezone.utc)

    @field_validator("metadata")
    @classmethod
    def _bounded_metadata(cls, v: dict[str, Any]) -> dict[str, Any]:
        if len(v) > 64:
            raise ValueError("metadata has too many keys")
        for k, val in v.items():
            if not isinstance(k, str) or len(k) > 64:
                raise ValueError("metadata keys must be short strings")
            if isinstance(val, str) and len(val) > MAX_TEXT:
                raise ValueError(f"metadata value for {k} too long")
        # Nested lists/dicts are allowed but bounded, so one event cannot carry megabytes of attacker data.
        if _depth(v) > MAX_METADATA_DEPTH + 1:
            raise ValueError(f"metadata nested deeper than {MAX_METADATA_DEPTH} levels")
        if len(json.dumps(v, default=str)) > MAX_METADATA_BYTES:
            raise ValueError(f"metadata larger than {MAX_METADATA_BYTES} bytes")
        return v

    @property
    def ts(self) -> float:
        return self.timestamp.timestamp()

    @property
    def is_policy_violation(self) -> bool:
        """Observed behaviour contradicts an explicit deny policy."""
        return self.expected_policy.startswith("deny") and self.action != "blocked"

    def to_row(self) -> dict[str, Any]:
        d = self.model_dump(mode="json")
        return d
