# Database and retention (v1)

Kausalyx stores everything in one SQLite file (`KX_DB_PATH`), in WAL mode. v1 keeps SQLite: the measured load (about 2,700–3,100 events/s batched on one process, see [PERFORMANCE.md](PERFORMANCE.md)) is well above what a single deployment of the intended size produces, and SQLite keeps deployment to one file with no extra service. A move to another database is not planned until a deployment shows the need.

## What is stored

| Table | Contents |
|---|---|
| `events` | Every accepted event, with its integrity state, `simulated` flag, arrival order (`ingest_seq`) and content hash |
| `raw_ingest` | Raw bodies of rejected-but-kept events (for example a wrongly signed event in secure mode) |
| `incidents`, `incident_status_history`, `incident_anchors` | Incident records, lifecycle history, and the anchor event that keeps an incident id stable |
| `notifications` | Notification attempts and the provider's reported status |
| `isolation_requests` | Two-person isolation workflow |
| `users` | Users, roles, scrypt hashes |
| `config` | Policies, engine settings, destinations |
| `audit_log` | Hash-chained, append-only audit log |
| `schema_version` | Applied migrations |

## Migrations

Applied in order at startup. Each is idempotent.

| Migration | Change |
|---|---|
| 001_init | Base schema |
| 002_arrival_order | Arrival order and content hash per event. A restart replays events in arrival order, so the engine reaches the same result as it did live (baseline defect D1). Existing rows get an order from their timestamps. |
| 003_incident_lifecycle | Lifecycle new → investigating → confirmed or benign → resolved → reopened, with history. v0.x statuses are mapped (open → new, contained → investigating, closed → resolved) and each mapped row gets one history entry. |
| 004_incident_anchors | Stable incident ids. After a rebuild (restart, retention, restore) a cluster that contains an incident's anchor event gets that incident's id back, so workflow, history and audit entries stay attached. |
| 005_audit_append_only | Triggers that refuse UPDATE and DELETE on `audit_log` |

## Restart behaviour

At startup the engine is rebuilt from stored events in arrival order. Incident ids, status, assignee and history survive a restart; this is tested and was checked in the Docker job in CI (incidents still present after a container restart).

## Backup, verify and restore

```bash
python -m kausalyx.admin backup  --out /backups/kx-2026-12-18.db   # online, consistent, then verified
python -m kausalyx.admin verify  /backups/kx-2026-12-18.db         # integrity_check + audit chain
python -m kausalyx.admin restore /backups/kx-2026-12-18.db --yes   # server stopped; old file kept
```

- Backups use SQLite's online backup API, so the server can keep running. A backup never overwrites an existing file.
- Admins can also start a backup from the UI or `POST /api/admin/backup`.
- Restore checks the backup first and keeps the old database next to it.
- Backup, retention and restore each write an audit entry.

## Retention

```bash
python -m kausalyx.admin retention --days 30
```

or `POST /api/admin/retention` (admin). Retention deletes telemetry older than N days **that is not part of any incident**, plus raw ingest records older than N days. Incident evidence is never removed, so an incident's reconstruction stays complete. The minimum is one day. The engine is rebuilt afterwards; incident ids stay stable through their anchors.

There is no automatic schedule in v1. Run the command from cron or a systemd timer.

Note: events older than `KX_MAX_EVENT_AGE_S` are refused at ingest, so retention never has to accept an event older than the store keeps.

## Demo data

A store holds either simulated demo data or live telemetry, never both. To switch a demo store to live use:

```bash
python -m kausalyx.admin clear-demo --yes   # stop the server first; refused if any live event exists
```

## Storage failures

If a write fails (disk full, locked or unreadable file) the API answers 503 `storage unavailable; the request was not stored`, without SQL or paths. Live updates are published only after the commit, so the UI never shows an event that was not stored. Collectors keep the batch and retry.

## Size

One measured store held 980 demo events, their incidents and audit entries in 1.7 MB, about 1.75 KB per event. Size depends on metadata. At that rate a fleet sending 10 events/s stores about 1.5 GB a day before retention. Collector health is derived from heartbeat events, so it needs no table of its own.
