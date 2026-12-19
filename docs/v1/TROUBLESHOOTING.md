# Troubleshooting (v1)

## The server will not start

| Message | Cause | Fix |
|---|---|---|
| `KX_JWT_SECRET is required in secure mode` | Secure mode (the default) without a secret | Set a 32+ character secret, or set `KX_MODE=dev` for a local demo |
| `KX_JWT_SECRET must be at least 32 characters` | Short secret | Generate one: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `KX_MODE must be one of ('secure', 'dev')` | Typo | Fix the value |
| `KX_ALLOW_FUTURE_TIMESTAMPS ... refused in secure mode` | Testing switch in secure mode | Remove it |
| Compose: `set KX_JWT_SECRET (32+ chars) in .env` | No `.env` or no secret | `cp .env.example .env` and fill it in |
| `unable to open database file` | `KX_DB_PATH` folder missing or not writable (in Docker: not under `/data`) | Create the folder or fix permissions |

## I cannot sign in

- First-start passwords are in `initial-credentials.txt` next to the database, unless `KX_*_PASSWORD` were set.
- 429 means login throttling (5 a minute per address, 10 a minute per account). Wait a minute.
- In dev mode without `KX_JWT_SECRET`, sessions end when the server restarts.

## Events are not arriving

Look at the ingest response first; it gives counts and up to 20 reasons.

| Symptom | Cause | Fix |
|---|---|---|
| 401 | Wrong or missing `X-Kausalyx-Ingest-Token`, or `KX_INGEST_TOKEN` empty on the server | Set the same token on both sides |
| `unsigned source not accepted (KX_REQUIRE_SIGNATURES=1)` | The event's `source` has no key in `KX_COLLECTOR_KEYS` | Add `source=key` on the server |
| Events rejected from a keyed source | Wrong key, or the event was changed after signing | Use the same key on both sides; sign the exact JSON you send |
| `timestamp Ns in the future` | Collector clock ahead by more than 300 s | Fix the host clock (NTP) |
| `timestamp Ns old ...` | Event older than `KX_MAX_EVENT_AGE_S` | Expected for old replays; raise the limit only for deliberate back-fills |
| `sequence number already seen ... (replay)` | A collector restarted without a new instance id, or a real replay | Restart the collector (it picks a new instance id) |
| 409 `this event store holds simulated demo data` | Live ingest into a demo store | Use a separate database, or `python -m kausalyx.admin clear-demo --yes` |
| 413 | Body above `KX_MAX_BODY_BYTES` | Send smaller batches (hostwatch does this already) |
| 429 | Ingest rate limit | Raise `KX_INGEST_RATE_PER_MIN` or batch more events per request |
| 503 `storage unavailable` | Disk full or database locked | Free space; nothing from that request was stored, so the collector's retry is safe |

## hostwatch reports nothing

- `--agent` is required and must match the agent's process name or command line. Children inherit the match. hostwatch never reports its own process tree.
- File reads only appear while a file is held open at poll time; short reads are missed. DNS is not observed. See [COLLECTOR.md](COLLECTOR.md).
- Agents under another user need permission to read their process information; on Linux unreadable descriptors fall back to `/proc/<pid>/fd`, which still needs access.
- On the Agent Fleet page, a collector shows as silent when its heartbeats stop, and gaps show missing sequence numbers.

## The live view stops updating

- The browser reconnects by itself and reloads state. Close code 4401 means the session expired: sign in again. 4409 means the browser fell behind; it reloads. 1013 means 64 live connections are already open.
- Behind a reverse proxy, make sure WebSocket upgrades on `/api/ws` are forwarded.

## An incident I expected is missing, or an unexpected one appeared

- Open the incident's completeness panel: missing key steps or telemetry gaps explain most misses.
- Each edge shows its rule, evidence, strength and an explanation; the evidence class (observed, correlated, inferred, suspected, unverified) says how much to trust it.
- Known weak areas are in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md): agent-to-agent pipelines that look like attacks, DNS-only chains, missing key steps.

## Isolation will not approve

- The requester cannot approve their own request; a different admin must.
- The approver must type the workload id exactly.
- Requests expire after `KX_ISOLATION_REQUEST_TTL_S`; request again.
- With `KX_ISOLATION_ADAPTER=none` (the default) an approval is recorded but nothing executes. That is intended.

## Backups

- `backup` refuses to overwrite an existing file. Choose a new name.
- `restore` needs the server stopped and `--yes`, and it checks the backup first.
- `verify` reports both the SQLite integrity check and the audit chain.
