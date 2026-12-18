"""SQLite persistence with ordered SQL migrations and a hash-chained audit log."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterator

MIGRATIONS = Path(__file__).parent / "migrations"


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.lock = threading.RLock()
        self.migrate()

    def migrate(self) -> list[int]:
        applied = []
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL)")
            done = {r[0] for r in self.conn.execute("SELECT version FROM schema_version")}
            for f in sorted(MIGRATIONS.glob("*.sql")):
                v = int(f.name.split("_")[0])
                if v in done:
                    continue
                self.conn.executescript("BEGIN;" + f.read_text() + f";INSERT INTO schema_version VALUES ({v}, {time.time()});COMMIT;")
                applied.append(v)
        return applied

    def execute(self, sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.conn.execute(sql, params)

    def all(self, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
        with self.lock:
            r = self.conn.execute(sql, params).fetchone()
        return dict(r) if r else None

    # ------------------------------------------------------------------ config
    def get_config(self, key: str, default: Any = None) -> Any:
        r = self.one("SELECT value FROM config WHERE key=?", (key,))
        return json.loads(r["value"]) if r else default

    def set_config(self, key: str, value: Any) -> None:
        self.execute("INSERT INTO config(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (key, json.dumps(value)))

    # ------------------------------------------------------------------- audit
    def audit(self, actor: str, action: str, target: str | None = None, detail: Any = None) -> None:
        with self.lock:
            last = self.conn.execute("SELECT hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
            prev = last[0] if last else "genesis"
            ts = time.time()
            d = json.dumps(detail, default=str, sort_keys=True) if detail is not None else None
            h = hashlib.sha256(f"{prev}|{ts}|{actor}|{action}|{target}|{d}".encode()).hexdigest()
            self.conn.execute("INSERT INTO audit_log(ts, actor, action, target, detail, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
                              (ts, actor, action, target, d, prev, h))

    def verify_audit_chain(self) -> tuple[bool, int | None]:
        prev = "genesis"
        for r in self.all("SELECT * FROM audit_log ORDER BY seq"):
            h = hashlib.sha256(f"{prev}|{r['ts']}|{r['actor']}|{r['action']}|{r['target']}|{r['detail']}".encode()).hexdigest()
            if r["prev_hash"] != prev or r["hash"] != h:
                return False, r["seq"]
            prev = r["hash"]
        return True, None

    def iter_events(self) -> Iterator[dict[str, Any]]:
        """Stored events in the order they were accepted (v1: arrival order, not timestamp order, so a restart
        rebuilds exactly the clusters and incident ids the live engine had)."""
        with self.lock:
            rows = self.conn.execute("SELECT body FROM events ORDER BY ingest_seq").fetchall()
        for r in rows:
            yield json.loads(r[0])

    def next_ingest_seq(self) -> int:
        r = self.one("SELECT COALESCE(MAX(ingest_seq), 0) AS n FROM events")
        return int(r["n"] if r else 0) + 1

    def known_event(self, event_id: str, content_hash: str | None) -> str | None:
        """Authoritative duplicate check against stored events (the normaliser's memory is bounded)."""
        if self.one("SELECT 1 FROM events WHERE event_id=?", (event_id,)):
            return "event_id already ingested"
        if content_hash and self.one("SELECT 1 FROM events WHERE content_hash=?", (content_hash,)):
            return "identical content already ingested"
        return None
