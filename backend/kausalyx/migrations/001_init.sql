-- Kausalyx schema v1
CREATE TABLE IF NOT EXISTS events (
    event_id      TEXT PRIMARY KEY,
    ts            REAL NOT NULL,
    agent_id      TEXT NOT NULL,
    host_id       TEXT NOT NULL,
    category      TEXT NOT NULL,
    severity      TEXT NOT NULL,
    anomaly       REAL NOT NULL,
    notable       INTEGER NOT NULL,
    simulated     INTEGER NOT NULL,
    body          TEXT NOT NULL            -- full normalised event JSON
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_agent ON events(agent_id, ts);

CREATE TABLE IF NOT EXISTS raw_ingest (       -- exact bytes received, for replay and forensics
    seq       INTEGER PRIMARY KEY AUTOINCREMENT,
    received  REAL NOT NULL,
    fmt       TEXT NOT NULL,
    simulated INTEGER NOT NULL,
    status    TEXT NOT NULL,
    reason    TEXT,
    body      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incidents (
    id             TEXT PRIMARY KEY,
    created_at     REAL NOT NULL,
    updated_at     REAL NOT NULL,
    status         TEXT NOT NULL DEFAULT 'open',   -- open | investigating | contained | closed
    assignee       TEXT,
    severity_override TEXT,
    confirmed      INTEGER NOT NULL DEFAULT 0,
    containment    TEXT
);

CREATE TABLE IF NOT EXISTS users (
    username   TEXT PRIMARY KEY,
    role       TEXT NOT NULL CHECK (role IN ('viewer', 'analyst', 'admin')),
    pw_hash    TEXT NOT NULL,
    email      TEXT,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    seq        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         REAL NOT NULL,
    actor      TEXT NOT NULL,
    action     TEXT NOT NULL,
    target     TEXT,
    detail     TEXT,
    prev_hash  TEXT NOT NULL,
    hash       TEXT NOT NULL                       -- hash chain: tampering breaks verification
);

CREATE TABLE IF NOT EXISTS isolation_requests (
    id          TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL,
    workload_id TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    requested_at REAL NOT NULL,
    reason      TEXT,
    status      TEXT NOT NULL DEFAULT 'pending',    -- pending | approved | rejected | executed | failed
    decided_by  TEXT,
    decided_at  REAL,
    result      TEXT
);

CREATE TABLE IF NOT EXISTS notifications (
    id          TEXT PRIMARY KEY,
    incident_id TEXT,
    channel     TEXT NOT NULL,                      -- inapp | email | webhook
    destination TEXT NOT NULL,
    audience    TEXT NOT NULL,                      -- engineer | manager
    created_at  REAL NOT NULL,
    status      TEXT NOT NULL,                      -- queued | delivered | failed | not_configured
    provider_response TEXT,
    delivered_at REAL,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS config (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
