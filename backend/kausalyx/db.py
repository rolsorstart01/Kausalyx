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


def check_file(path: Path | str) -> dict[str, Any]:
    """Integrity check of a database file: SQLite's own check, the audit chain, and row counts."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("events", "incidents", "audit_log", "users") if t in tables}
        version = con.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] if "schema_version" in tables else None
        prev, chain_ok = "genesis", True
        if "audit_log" in tables:
            for seq, ts, actor, action, target, detail, prev_hash, h in con.execute(
                    "SELECT seq, ts, actor, action, target, detail, prev_hash, hash FROM audit_log ORDER BY seq"):
                exp = hashlib.sha256(f"{prev}|{ts}|{actor}|{action}|{target}|{detail}".encode()).hexdigest()
                if prev_hash != prev or h != exp:
                    chain_ok = False
                    break
                prev = h
    finally:
        con.close()
    return {"ok": ok and chain_ok, "integrity_check": ok, "audit_chain": chain_ok, "schema_version": version,
            "counts": counts}


def restore_file(backup: Path | str, db_path: Path | str) -> dict[str, Any]:
    """Replace the database at db_path with a verified backup. The server must be stopped. The current file is
    kept next to it as <name>.pre-restore-<time> (with its -wal/-shm if present)."""
    backup, db_path = Path(backup), Path(db_path)
    check = check_file(backup)
    if not check["ok"]:
        raise RuntimeError(f"backup failed verification, not restored: {check}")
    kept = None
    if db_path.exists():
        kept = db_path.with_name(f"{db_path.name}.pre-restore-{int(time.time())}")
        src = sqlite3.connect(str(db_path))
        try:
            dst = sqlite3.connect(str(kept))
            src.backup(dst)
            dst.close()
        finally:
            src.close()
    src = sqlite3.connect(f"file:{backup}?mode=ro", uri=True)
    dst = sqlite3.connect(str(db_path))
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    return {"restored_from": str(backup), "previous_copy": str(kept) if kept else None, **check_file(db_path)}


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

    # ------------------------------------------------------------------ backup (v1)
    def backup_to(self, dest: Path | str) -> dict[str, Any]:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            raise FileExistsError(f"{dest} already exists; refusing to overwrite a backup")
        with self.lock:
            target = sqlite3.connect(str(dest))
            try:
                self.conn.backup(target)
            finally:
                target.close()
        check = check_file(dest)
        if not check["ok"]:
            dest.unlink(missing_ok=True)
            raise RuntimeError(f"backup failed verification: {check}")
        return check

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
