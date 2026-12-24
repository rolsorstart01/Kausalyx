"""Runtime configuration from environment variables (see .env.example)."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def _keys(spec: str) -> dict[str, bytes]:
    """KX_COLLECTOR_KEYS='source=hexkey,source2=hexkey2'."""
    out: dict[str, bytes] = {}
    for part in filter(None, (p.strip() for p in spec.split(","))):
        name, _, key = part.partition("=")
        if name and key:
            out[name] = key.encode()
    return out


MODES = ("secure", "dev")


def _flag(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None or v == "" else v == "1"


@dataclass
class Settings:
    # secure (default): persistent JWT secret required, unsigned live events rejected, no timestamp replay.
    # dev: explicitly less secure, for local demos and development; every relaxation is listed in
    # security_warnings, shown in the UI and written to the audit log at startup.
    mode: str = field(default_factory=lambda: os.getenv("KX_MODE", "secure").strip().lower())
    db_path: Path = field(default_factory=lambda: Path(os.getenv("KX_DB_PATH", "data/kausalyx.db")))
    jwt_secret: str = field(default_factory=lambda: os.getenv("KX_JWT_SECRET", ""))
    token_ttl_s: int = field(default_factory=lambda: int(os.getenv("KX_TOKEN_TTL_S", "28800")))
    collector_keys: dict[str, bytes] = field(default_factory=lambda: _keys(os.getenv("KX_COLLECTOR_KEYS", "")))
    ingest_token: str = field(default_factory=lambda: os.getenv("KX_INGEST_TOKEN", ""))
    analyst_model: str | None = field(default_factory=lambda: os.getenv("KX_ANALYST_MODEL") or None)
    ollama_url: str = field(default_factory=lambda: os.getenv("KX_OLLAMA_URL", "http://127.0.0.1:11434"))
    analyst_api: str = field(default_factory=lambda: os.getenv("KX_ANALYST_API", "ollama"))  # ollama | openai
    analyst_url: str | None = field(default_factory=lambda: os.getenv("KX_ANALYST_URL") or None)
    analyst_api_key: str | None = field(default_factory=lambda: os.getenv("KX_ANALYST_API_KEY") or None)
    analyst_timeout_s: float = field(default_factory=lambda: float(os.getenv("KX_ANALYST_TIMEOUT_S", "90")))
    smtp_host: str | None = field(default_factory=lambda: os.getenv("KX_SMTP_HOST") or None)
    smtp_port: int = field(default_factory=lambda: int(os.getenv("KX_SMTP_PORT", "1025")))
    smtp_from: str = field(default_factory=lambda: os.getenv("KX_SMTP_FROM", "kausalyx@localhost"))
    bootstrap_users: str = field(default_factory=lambda: os.getenv("KX_BOOTSTRAP_USERS", ""))
    static_dir: Path = field(default_factory=lambda: Path(os.getenv("KX_STATIC_DIR", "../frontend/dist")))
    cors_origins: list[str] = field(default_factory=lambda: [o for o in os.getenv(
        "KX_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o])
    isolation_adapter: str = field(default_factory=lambda: os.getenv("KX_ISOLATION_ADAPTER", "none"))
    allow_replay: bool = field(default_factory=lambda: os.getenv("KX_ALLOW_FUTURE_TIMESTAMPS", "0") == "1")
    # Reject live events whose source has no registered HMAC key (instead of keeping them as UNSIGNED).
    # Unset: on in secure mode, off in dev mode.
    require_signatures: bool | None = field(default_factory=lambda: (
        None if not os.getenv("KX_REQUIRE_SIGNATURES") else os.getenv("KX_REQUIRE_SIGNATURES") == "1"))
    security_warnings: list[str] = field(default_factory=list)
    ingest_rate_per_min: int = field(default_factory=lambda: int(os.getenv("KX_INGEST_RATE_PER_MIN", "600")))
    # language-model analyst calls per user per minute (only counted when KX_ANALYST_MODEL is set)
    analyst_rate_per_min: int = field(default_factory=lambda: int(os.getenv("KX_ANALYST_RATE_PER_MIN", "20")))
    # v1: live events older than this are refused (0 disables); request bodies above this size get 413.
    max_event_age_s: float = field(default_factory=lambda: float(os.getenv("KX_MAX_EVENT_AGE_S", str(7 * 86400))))
    max_body_bytes: int = field(default_factory=lambda: int(os.getenv("KX_MAX_BODY_BYTES", str(8 * 1024 * 1024))))

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"KX_MODE must be one of {MODES}, not {self.mode!r}")
        secure = self.mode == "secure"
        if self.require_signatures is None:
            self.require_signatures = secure
        w = self.security_warnings
        if not self.jwt_secret:
            if secure:
                raise ValueError("KX_JWT_SECRET is required in secure mode (32+ characters). "
                                 "For a local demo set KX_MODE=dev, which is less secure.")
            # Ephemeral secret: tokens stop working after restart.
            self.jwt_secret = secrets.token_hex(32)
            w.append("ephemeral JWT secret: sessions end on restart")
        if len(self.jwt_secret) < 32:
            raise ValueError("KX_JWT_SECRET must be at least 32 characters")
        if self.allow_replay:
            if secure:
                raise ValueError("KX_ALLOW_FUTURE_TIMESTAMPS is a replay/testing switch and is refused in secure mode")
            w.append("future and replayed timestamps accepted")
        if not self.require_signatures:
            w.append("unsigned live events are accepted (stored and shown as UNSIGNED)")
        elif not self.collector_keys:
            w.append("signatures required but no collector keys configured: all live ingest will be rejected")
        if not secure:
            w.insert(0, "DEVELOPMENT MODE: less secure configuration, not for production")
