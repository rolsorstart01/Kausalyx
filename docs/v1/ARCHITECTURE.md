# Architecture (v1)

```
 hostwatch (host, out of process) ─┐
 collector.py (audit hook, lab)    ─┼─ POST /api/ingest ─┐   ingest token + per-source HMAC
 simulator (demo, in the server)   ─┘                     │   (demo data is kept in its own store)
                                                          ▼
 api.py        FastAPI: body-size limit, rate limits, auth, JSON validation
 service.py    one lock, one SQLite transaction per request; live updates published after commit
   normalize.py   schema, UTC timestamps, age limit, duplicates (memory + database), signatures,
                  sequence numbers (gaps, replays)
   pipeline.py    watchdog for silent collectors, incident tracking with stable ids (anchors)
   correlation.py anomaly + policy scoring, ten relationship rules, clusters, escalation ladder
 db.py         SQLite (WAL), ordered migrations, append-only audit log and status history
 reconstruct.py / graph.py / reports.py / analyst.py   views of one incident
 response.py   lifecycle, assignment, two-person isolation through an adapter
 alerting.py   in-app, email, signed webhooks
 Hub           WebSocket fan-out with sequence numbers, lag detection, capped subscribers
 frontend/     React app served by the API
```

## Process model

One server process. The correlation engine lives in memory; SQLite is the system of record. On start the service replays every stored event, **in arrival order** (`events.ingest_seq`), through a fresh engine, so a restart rebuilds the same clusters, and incident ids are pinned to their first event (`incident_anchors`) so workflow state stays on the same incident.

Ingest is serialised: a request takes the service lock, opens `BEGIN IMMEDIATE`, normalises and correlates each event, stores events, raw bodies and incident rows, and commits. If anything fails (for example disk full) the transaction is rolled back, the engine is rebuilt from what is stored, and the client gets 503 "the request was not stored". Live updates are queued during the request and published only after the commit, so the UI never shows an event the database does not hold.

## Data flow for one event

1. **API.** The raw body is read up to `KX_MAX_BODY_BYTES` (413 above). The ingest token is checked, then the per-address rate limit (429).
2. **Separation.** A store holding demo data refuses live ingest (409), and a store holding live data refuses demos.
3. **Normalise.** Adapter (`native`, `docker`) → schema validation (`schema.py`) → signature check against `KX_COLLECTOR_KEYS` (`verified` / `unsigned` / `invalid`) → in secure mode unsigned or invalid live events are rejected → timestamp checks (more than 300 s in the future, or older than `KX_MAX_EVENT_AGE_S`) → duplicate check (event id or content hash, in memory then in the database) → sequence check per collector stream (a gap creates a `telemetry_gap` event; a reused number on a verified stream under a new id is a replay and is rejected).
4. **Score.** Policy findings, anomaly percentile from the per-role bigram model, rarity of the resource for the role, single-event severity, attack stage.
5. **Relate.** Look back through indices for relationships with earlier events (and, for late arrivals, forward to events already seen). See [CORRELATION_RULES.md](CORRELATION_RULES.md).
6. **Cluster and classify.** Union-find merge on kept edges; cluster evidence, progression and impact; escalation ladder. See [DETECTION_ENGINE.md](DETECTION_ENGINE.md).
7. **Store and publish.** Event row, raw body, incident row; then WebSocket messages.

## Live updates

The WebSocket at `/api/ws` takes the JWT as its first message (never in the URL). The server sends `hello` with the current sequence number, then every update with a sequence number, and a `ping` every 15 s. A client that falls behind (a backlog of 2,000 updates) is closed with 4409 so it reloads state; it is never left connected and silently starved. A token that expires closes the socket with 4401. At most 64 subscribers (1013 above that). The client reloads from the REST API on every reconnect.

## Why SQLite stays

The audit found no need to leave SQLite: one node, tens of agents, ingest measured at about 2,700–3,100 events per second batched ([PERFORMANCE.md](PERFORMANCE.md)). WAL mode, one connection guarded by a lock, explicit transactions. Moving to Postgres would add an operational dependency without fixing a demonstrated problem. The trade-off: one writer, one node, no horizontal scaling. See [DATABASE_AND_RETENTION.md](DATABASE_AND_RETENTION.md).

## Architecture changes in v1

No component was replaced. The changes inside existing modules, each with tests:

| Change | Why | Trade-off | Migration |
|---|---|---|---|
| Arrival-order replay (`ingest_seq`) | Restart produced different incidents (audit D1) | None measurable | `002_arrival_order.sql`, backfilled from rowid |
| Status history table, new lifecycle | Brief required lifecycle with who and when | Old statuses mapped (open→new, contained→investigating, closed→resolved) | `003_incident_lifecycle.sql`, history rows written with actor `migration` |
| Incident anchors | Stable incident ids across retention and restarts | One extra table | `004_incident_anchors.sql` |
| Append-only triggers on audit log and status history | Rows could be edited with database access (audit S6) | A deliberate edit now needs dropping the trigger, which is visible | `005_audit_append_only.sql` |
| One transaction per ingest request, outbox for live updates | Disk-full or crash mid-request could leave memory and disk different | Requests are serialised (already were) | none |

## Roles

| Role | Can |
|---|---|
| viewer | read everything except users and the audit log |
| analyst | plus change status, assign, escalate, notify, request isolation, run the analyst and demos |
| admin | plus confirm incidents, decide isolation, edit policies, engine settings and destinations, manage users, read the audit log, back up, apply retention, reset a demo store |
