"""Event signing and verification.

Collectors sign each raw event with an HMAC key shared with the ingest service.
A bad signature does not drop the event: it is kept, marked INVALID and raised
as possible telemetry manipulation, because silently discarding it would hide
exactly the tampering we want analysts to see.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

SIGNATURE_FIELD = "signature"


def canonical(raw: dict[str, Any]) -> bytes:
    body = {k: v for k, v in raw.items() if k != SIGNATURE_FIELD}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()


def sign(raw: dict[str, Any], key: bytes) -> str:
    return hmac.new(key, canonical(raw), hashlib.sha256).hexdigest()


def verify(raw: dict[str, Any], key: bytes) -> bool:
    sig = raw.get(SIGNATURE_FIELD)
    if not isinstance(sig, str):
        return False
    return hmac.compare_digest(sig, sign(raw, key))


def content_hash(raw: dict[str, Any]) -> str:
    """Hash used for duplicate detection; ignores the event id and signature."""
    body = {k: v for k, v in raw.items() if k not in (SIGNATURE_FIELD, "event_id")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
