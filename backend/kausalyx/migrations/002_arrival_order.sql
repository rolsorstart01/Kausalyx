-- v1: arrival order and content hash per stored event.
-- The engine's result depends on the order events arrive in (a late event correlates differently from one in
-- order), so a restart must replay events in arrival order, not timestamp order. Existing rows get their
-- insertion order (rowid), which is the order they were accepted in.
ALTER TABLE events ADD COLUMN ingest_seq INTEGER;
UPDATE events SET ingest_seq = rowid WHERE ingest_seq IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_ingest_seq ON events(ingest_seq);
-- Content hash used for duplicate detection (identical content under a new id). NULL for rows stored before v1.
ALTER TABLE events ADD COLUMN content_hash TEXT;
CREATE INDEX IF NOT EXISTS idx_events_content_hash ON events(content_hash);
