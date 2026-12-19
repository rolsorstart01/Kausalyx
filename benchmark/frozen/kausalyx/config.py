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


@dataclass
class Settings:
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
    require_signatures: bool = field(default_factory=lambda: os.getenv("KX_REQUIRE_SIGNATURES", "0") == "1")
    ingest_rate_per_min: int = field(default_factory=lambda: int(os.getenv("KX_INGEST_RATE_PER_MIN", "600")))

    def __post_init__(self) -> None:
        if not self.jwt_secret:
            # Ephemeral secret: tokens stop working after restart. Set KX_JWT_SECRET for persistence.
            self.jwt_secret = secrets.token_hex(32)
        if len(self.jwt_secret) < 32:
            raise ValueError("KX_JWT_SECRET must be at least 32 characters")
