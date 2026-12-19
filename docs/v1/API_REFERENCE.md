# API reference (v1)

The machine-readable contract is [openapi.json](openapi.json), generated from the code with `python -m kausalyx.admin openapi --out docs/v1/openapi.json`. CI regenerates it and fails if the committed copy differs, so it cannot drift from the code.

In secure mode `/api/docs` and `/api/openapi.json` are not served (finding S8). In dev mode they are.

## Authentication

- `POST /api/auth/login` with `{"username", "password"}` returns a token and the user's role. The token is a JWT (HS256, `KX_JWT_SECRET`) that lasts `KX_TOKEN_TTL_S` (8 h by default).
- Send it as `Authorization: Bearer <token>`.
- Login is throttled per address (5 a minute) and per account (10 a minute, across addresses). Unknown users cost the same scrypt work as known ones, so timing does not reveal names.
- Roles are ordered viewer < analyst < admin. Each endpoint below names the lowest role that may call it.
- Ingest does not use a user token. It uses the `X-Kausalyx-Ingest-Token` header (`KX_INGEST_TOKEN`) plus per-event HMAC signatures. See [TELEMETRY_SCHEMA.md](TELEMETRY_SCHEMA.md).

## Endpoints

| Method and path | Role | Purpose |
|---|---|---|
| `POST /api/auth/login` | none | Sign in |
| `GET /api/auth/me` | viewer | Current user and role |
| `GET /api/health` | none | Liveness: `{"ok", "version", "mode"}`. Contains no data. |
| `POST /api/ingest` | ingest token | Submit telemetry: up to 5,000 events, 8 MiB |
| `GET /api/overview` | viewer | Counts, open incidents and integrity totals for the Command Centre |
| `GET /api/agents` | viewer | Fleet agents with activity and incident counts |
| `GET /api/events` | viewer | Events, newest first. Filters: `agent`, `category`, `min_severity`, `notable`, `q`, `after`. Paging: `before` with `before_seq`. `limit` ≤ 1000. |
| `GET /api/incidents` | viewer | Incidents. Filter by `status`; `limit` ≤ 5000; `offset` |
| `GET /api/incidents/{id}` | viewer | Full reconstruction: timeline, edges, the ten-section explanation, completeness and evidence labels |
| `GET /api/incidents/{id}/graph` | viewer | Nodes and edges for the graph view |
| `GET /api/incidents/{id}/report` | viewer | Plain-text incident report |
| `GET /api/incidents/{id}/history` | viewer | Lifecycle and audit history of the incident |
| `POST /api/incidents/{id}/status` | analyst | Lifecycle transition: `{"status", "note"}` with status `new`, `investigating`, `benign`, `resolved` or `reopened`. Confirming is a separate admin endpoint. Benign / false positive needs a reason of 10+ characters. |
| `POST /api/incidents/{id}/assign` | analyst | `{"assignee"}` |
| `POST /api/incidents/{id}/escalate` | analyst | `{"severity", "note"}` |
| `POST /api/incidents/{id}/confirm` | admin | `{"verification"}`: 20+ characters describing the independent verification |
| `POST /api/incidents/{id}/notify` | analyst | Send to configured destinations. The response reports the provider's status (`accepted_by_smtp`, `not_configured`, ...), never "delivered". |
| `POST /api/incidents/{id}/analyst` | analyst | Optional AI analyst summary (advisory; see [SECURITY_MODEL.md](SECURITY_MODEL.md)) |
| `POST /api/incidents/{id}/isolation` | analyst | Request isolation: `{"workload_id", "reason"}`. Creates a pending request; nothing executes. |
| `POST /api/isolation/{rid}/decision` | admin | `{"approve", "workload_id"}`. Must be a different person from the requester, and must restate the workload id to approve. |
| `GET /api/collectors` | viewer | Collector health: last heartbeat, capabilities, counters, gaps, silence |
| `GET /api/config` | viewer | Mode, security warnings, policies, engine settings, destinations (secrets never returned) |
| `PUT /api/config/policies` | admin | Replace policy rules |
| `PUT /api/config/engine` | admin | Engine thresholds |
| `PUT /api/config/destinations` | admin | Notification destinations |
| `POST /api/admin/backup` | admin | Online backup next to the database, verified |
| `POST /api/admin/retention` | admin | Delete telemetry not referenced by an incident, older than N days |
| `GET /api/users`, `POST /api/users`, `PUT /api/users/{name}/role` | admin | User management |
| `GET /api/audit` | admin | Hash-chained audit log, with a chain verification result |
| `GET /api/model` | viewer | Anomaly baseline and detector version (hash) |
| `GET /api/demo/scenarios` | viewer | Demo scenarios |
| `POST /api/demo/run` | analyst | Run a labelled simulated scenario. Returns 409 if the store holds live telemetry. |
| `WS /api/ws` | viewer | Live updates (below) |

### Common errors

| Status | Meaning |
|---|---|
| 400 | Invalid input, with the validation message |
| 401 | Missing, invalid or expired token |
| 403 | Role too low |
| 404 | Unknown incident, request or user |
| 409 | Workflow conflict (transition not allowed, request already decided, demo and live data mixed, duplicate user) |
| 413 | Body larger than `KX_MAX_BODY_BYTES` |
| 422 | Request shape invalid |
| 429 | Rate limit |
| 503 | Storage failure, such as a full disk. Nothing from the request was stored. |

Error bodies never contain secrets, stack traces or SQL.

## WebSocket `/api/ws`

1. Connect. Within 5 s send `{"token": "<jwt>"}` as the first message. The token never goes in the URL.
2. The server answers `{"type": "hello", "seq": n}`. Each later message carries an increasing `seq`.
3. Messages are `event`, `incident` and `collector` updates, plus a `ping` every 15 s.

| Close code | Meaning | What the client does |
|---|---|---|
| 4401 | No token, bad token, deleted user, or token expired while connected | Sign in again |
| 4409 | The client fell behind the 2,000-message backlog | Reload state from REST and reconnect |
| 1013 | 64 live connections already open | Retry later |

The browser client reconnects with backoff and reloads state over REST after any reconnect, so a missed message never leaves a stale view.
