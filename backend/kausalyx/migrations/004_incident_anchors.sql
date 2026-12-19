-- v1: stable incident ids. Each incident is anchored to its earliest event. When the engine is rebuilt from
-- stored events (restart, retention, restore), a cluster containing an anchor event gets that incident's id
-- back, so workflow rows, status history and audit entries keep pointing at the same incident even if
-- earlier telemetry was removed by retention.
CREATE TABLE IF NOT EXISTS incident_anchors (
    incident_id  TEXT PRIMARY KEY,
    anchor_event TEXT NOT NULL UNIQUE,
    created_at   REAL NOT NULL
);
