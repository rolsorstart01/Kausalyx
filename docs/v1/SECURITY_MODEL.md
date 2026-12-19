# Security model (v1)

What Kausalyx protects, in priority order: the integrity of evidence, the integrity of response, the confidentiality of secrets, and the honesty of output. Threats and their status are in [THREAT_MODEL.md](THREAT_MODEL.md).

## Modes

| | `KX_MODE=secure` (default) | `KX_MODE=dev` |
|---|---|---|
| JWT secret | `KX_JWT_SECRET` required (32+ characters); startup fails without it | Ephemeral secret allowed; sessions end on restart |
| Unsigned live events | Rejected | Stored and labelled `unsigned` |
| Wrongly signed events from a keyed source | Rejected; raw body kept in `raw_ingest` as evidence | Stored, labelled `invalid`, shown in red |
| Replayed or future timestamps | Refused | `KX_ALLOW_FUTURE_TIMESTAMPS=1` may allow them (testing only) |
| `/api/docs`, `/api/openapi.json` | Not served | Served |

Every dev-mode relaxation is listed in `security_warnings`, written to the audit log at startup, returned by `/api/config` and shown in the UI.

## Identity and access

- Users have one role: viewer (read), analyst (investigate, request isolation, run the demo), admin (confirm incidents, decide isolation, configuration, users, backup, retention, audit).
- Passwords: scrypt. 10+ characters. First-start passwords come from `KX_ADMIN_PASSWORD` and the other two variables. Any left empty are generated and written once to `initial-credentials.txt` (mode 0600) next to the database; delete it after first use.
- Tokens: JWT HS256, lifetime `KX_TOKEN_TTL_S`. The WebSocket takes the token as its first message, never in the URL, and closes the connection when the token expires or the user is deleted.
- Login throttling per address and per account. Throttling tables are bounded in size.
- **No token revocation.** A stolen token stays valid until it expires. Keep `KX_TOKEN_TTL_S` short in deployments where that matters. Planned for v1.1.

## Telemetry integrity

- Ingest needs the ingest token. Each event is signed with HMAC-SHA256 using its source's key from `KX_COLLECTOR_KEYS`. One key per source, so a compromised collector cannot sign as another.
- Replay protection: duplicate ids and content are refused; per-stream sequence numbers already seen under another id are refused; events older than `KX_MAX_EVENT_AGE_S` (7 days) or more than 300 s in the future are refused. De-duplication survives restarts because it is backed by the database, not only the in-memory cache.
- Loss is reported, not hidden: sequence gaps become `telemetry_gap` events, a collector that stops sending heartbeats becomes `collector_silent`, and the collector reports events it had to drop.
- Demo and live data never share a store. Simulated events are labelled `simulated` everywhere, and the API refuses to mix the two (409).

## Response and containment

Kausalyx recommends. It never isolates on its own.

- Isolation is a two-person workflow. An analyst requests it, naming the workload and a reason. A **different** admin decides. To approve, the admin must restate the workload id. A request expires after `KX_ISOLATION_REQUEST_TTL_S` (1 h), and only one request per workload may be pending.
- What an approval does depends on `KX_ISOLATION_ADAPTER`: `none` (default: nothing can execute), `simulated` (records a simulated result and touches nothing) or `lab` (stops only processes the local lab started). There is no adapter for real infrastructure in v1.
- The detection engine and the AI analyst have no path to the adapter.

## AI analyst (optional)

- Off unless `KX_ANALYST_MODEL` is set. Without it, a deterministic summary is shown.
- The model sees only the verified reconstruction. Telemetry is wrapped in a `<telemetry>` block marked as untrusted, and `<` is escaped so telemetry cannot close the block.
- Answers are discarded if they cite event or relationship ids not in the incident, name a fleet agent outside it, mention an IP or absolute path not in the evidence, claim an action was taken, or call the incident benign. Facts must cite events; hypotheses carry a confidence.
- Output is labelled advisory and untrusted. The model has no tools.

## Secrets

- Secrets come only from environment variables. They are never returned by the API, written to logs or error messages, or put in URLs.
- The frontend bundle contains no secrets; CI greps the built bundle for secret patterns. A guard script scans the diff for secret patterns.
- CI runs with `contents: read` permissions and does not persist checkout credentials. No repository secrets are used.

## Storage and audit

- SQLite in WAL mode. The audit log is hash-chained. Triggers (migration 005) stop the application's own connection from updating or deleting audit rows. Someone with write access to the database file can still drop the triggers and rewrite the whole chain. Ship the audit log to append-only storage if that matters.
- Backups are verified (SQLite integrity check and audit-chain check) before they count as done.

## Deployment hardening

The container runs as uid 10001 with a read-only root filesystem, `cap_drop: ALL` (CapEff 0, checked in CI), `no-new-privileges`, no Docker socket, only `/data` and `/tmp` writable, and the port bound to 127.0.0.1 in Compose. A strict Content-Security-Policy is sent with the web app. The host collector `hostwatch` runs outside the container as a normal user. See [DEPLOYMENT.md](DEPLOYMENT.md) and [COLLECTOR.md](COLLECTOR.md).
