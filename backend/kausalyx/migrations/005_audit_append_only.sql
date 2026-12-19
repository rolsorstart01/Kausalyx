-- v1: the audit log is append-only at the database level too. The hash chain already makes edits detectable;
-- these triggers make them fail through the application's own connection (an attacker with file access can
-- still drop the triggers, which the hash chain then exposes).
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
