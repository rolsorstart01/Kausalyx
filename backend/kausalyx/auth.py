"""Authentication (scrypt password hashes + HS256 JWT) and role-based access control."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
from pathlib import Path
from typing import Any

import jwt

from .db import Database

log = logging.getLogger("kausalyx.auth")
ROLES = ["viewer", "analyst", "admin"]
_N, _R, _P = 2**14, 8, 1


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${dk.hex()}"


_DUMMY_HASH: str | None = None


def burn_password_check(pw: str) -> None:
    """v1: same scrypt cost for an unknown user name as for a wrong password, so response time does not reveal
    which user names exist."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_hex(16))
    check_password(pw, _DUMMY_HASH)


def check_password(pw: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split("$")
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got.hex(), dk)
    except (ValueError, TypeError):
        return False


def role_at_least(role: str, minimum: str) -> bool:
    return ROLES.index(role) >= ROLES.index(minimum)


def issue_token(username: str, role: str, secret: str, ttl_s: int) -> str:
    now = int(time.time())
    return jwt.encode({"sub": username, "role": role, "iat": now, "exp": now + ttl_s}, secret, algorithm="HS256")


def decode_token(token: str, secret: str) -> dict[str, Any]:
    return jwt.decode(token, secret, algorithms=["HS256"])


def create_user(db: Database, username: str, role: str, password: str, email: str | None = None) -> None:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    if len(password) < 10:
        raise ValueError("password must be at least 10 characters")
    db.execute("INSERT INTO users(username, role, pw_hash, email, created_at) VALUES (?,?,?,?,?)",
               (username, role, hash_password(password), email, time.time()))


def bootstrap_users(db: Database, data_dir: Path) -> None:
    """First start only: create admin / analyst / viewer.

    Passwords come from KX_ADMIN_PASSWORD, KX_ANALYST_PASSWORD, KX_VIEWER_PASSWORD. Any that are unset are
    generated randomly and written once to <data_dir>/initial-credentials.txt (never logged, never hardcoded).
    """
    if db.one("SELECT 1 FROM users LIMIT 1"):
        return
    generated: list[str] = []
    for user in ROLES[::-1]:
        pw = os.getenv(f"KX_{user.upper()}_PASSWORD")
        if not pw:
            pw = secrets.token_urlsafe(14)
            generated.append(f"{user}: {pw}")
        create_user(db, user, user, pw)
    if generated:
        path = data_dir / "initial-credentials.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        # v1: created owner-only from the start (no window in which the file is world-readable)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("Generated on first start. Change these and delete this file.\n" + "\n".join(generated) + "\n")
        log.warning("Generated initial passwords for %d user(s); see %s", len(generated), path)
