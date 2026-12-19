-- v1: incident lifecycle new -> investigating -> confirmed | benign -> resolved -> reopened, with history.
-- Mapping of v0.x statuses: open -> new, investigating -> investigating, contained -> investigating (the
-- containment record in incidents.containment is kept), closed -> resolved. Each mapped row gets one history
-- entry by the actor 'migration' so the change is visible.
CREATE TABLE IF NOT EXISTS incident_status_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL,
    from_status TEXT,
    to_status   TEXT NOT NULL,
    actor       TEXT NOT NULL,
    at          REAL NOT NULL,
    note        TEXT
);
CREATE INDEX IF NOT EXISTS idx_status_history_incident ON incident_status_history(incident_id, id);
INSERT INTO incident_status_history(incident_id, from_status, to_status, actor, at, note)
    SELECT id, status,
           CASE status WHEN 'open' THEN 'new' WHEN 'contained' THEN 'investigating' WHEN 'closed' THEN 'resolved'
                       ELSE status END,
           'migration', strftime('%s', 'now'), 'v1 lifecycle mapping'
    FROM incidents WHERE status IN ('open', 'contained', 'closed');
UPDATE incidents SET status = CASE status WHEN 'open' THEN 'new' WHEN 'contained' THEN 'investigating'
                                          WHEN 'closed' THEN 'resolved' ELSE status END;
UPDATE incidents SET status = 'confirmed' WHERE confirmed = 1 AND status NOT IN ('resolved');
-- History is append-only: the audit log already records who changed what; this table must not be rewritten.
CREATE TRIGGER IF NOT EXISTS status_history_no_update BEFORE UPDATE ON incident_status_history
BEGIN SELECT RAISE(ABORT, 'incident_status_history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS status_history_no_delete BEFORE DELETE ON incident_status_history
BEGIN SELECT RAISE(ABORT, 'incident_status_history is append-only'); END;
