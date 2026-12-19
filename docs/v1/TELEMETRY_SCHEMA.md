# Telemetry schema (v1)

Code: `backend/kausalyx/schema.py` (`Event`), `normalize.py` (adapters and checks), `integrity.py` (signatures).

## Ingest request

```http
POST /api/ingest
x-kausalyx-ingest-token: <KX_INGEST_TOKEN>
content-type: application/json

{"format": "native", "events": [ {...}, {...} ]}
```

- `format`: `native` (default) or `docker` (`docker events --format '{{json .}}'` records).
- At most 5,000 events per request and `KX_MAX_BODY_BYTES` (8 MiB) per body.
- Response: `{"counts": {"accepted": n, "duplicate": n, "rejected": n}, "reasons": ["<event_id>: <reason>", ...]}` (up to 20 reasons). Events are accepted or rejected one by one; one bad event does not reject the request.

## Event fields (native format)

| Field | Type | Rules |
|---|---|---|
| `event_id` | string | `^[A-Za-z0-9][A-Za-z0-9._:\-/]{0,127}$`; generated if missing (then duplicates cannot be detected by id) |
| `timestamp` | ISO 8601 with time zone, or epoch seconds/nanoseconds | must carry a time zone; stored in UTC |
| `agent_id`, `workload_id`, `sandbox_id`, `host_id` | string | same pattern as `event_id` |
| `category` | enum | `process`, `file`, `network`, `dns`, `permission`, `container`, `resource`, `tool`, `auth`, `policy`, `collector` |
| `event_type` | string, 1–64 | e.g. `file_read`, `file_write`, `file_create`, `net_connect`, `dns_query`, `process_start`, `chmod`, `collector_heartbeat` |
| `resource` | string, ≤ 1024 | path, `ip:port`, domain, credential id … |
| `action` | string, 1–64 | e.g. `read`, `write`, `connect`, `exec` |
| `expected_policy` | string, ≤ 1024 | e.g. `allow`, `deny:...`; default `unspecified` |
| `observed` | string, ≤ 1024 | human-readable description |
| `source` | string, 1–128 | the collector name; selects the HMAC key in `KX_COLLECTOR_KEYS` |
| `metadata` | object | ≤ 64 keys, keys ≤ 64 chars, string values ≤ 1024 chars, nesting ≤ 4 levels, ≤ 8 KiB serialised |
| `signature` | hex string | HMAC-SHA256 over the canonical JSON of the event without `signature` (sorted keys, no spaces) |

Unknown top-level fields are rejected. `integrity` and `simulated` are set by the server and ignored if sent.

### Metadata the engine reads

| Key | Used for |
|---|---|
| `seq`, `collector_instance` | sequence gaps and replay detection per collector stream |
| `role` | anomaly model and rarity (the agent's role) |
| `pid`, `ppid`, `ancestry` | process lineage |
| `credential_id` | credential reuse |
| `resolved` (list of addresses) | DNS answer → connection |
| `bytes_out` | large egress |
| `capabilities`, `counters`, `delivery`, `version`, `platform`, `collector_config` | collector heartbeat (`event_type: collector_heartbeat`) |

## Checks, in order, with rejection reasons

| Check | Rejection reason (as returned) |
|---|---|
| format | `unknown format <fmt>` |
| object | `event must be an object` |
| adapter / timestamp parse | `adapter: <detail>` |
| signature (secure mode, source without a key) | `unsigned source not accepted (KX_REQUIRE_SIGNATURES=1)` |
| signature (secure mode, keyed source, missing or wrong signature) | rejected; raw body kept in `raw_ingest` |
| schema | `<field>: <validation message>` |
| future timestamp | `timestamp <n>s in the future` (more than 300 s) |
| age | `timestamp <n>s old; events older than <max>s are refused (KX_MAX_EVENT_AGE_S)` |
| duplicate id | counted as `duplicate`: `event_id already ingested` |
| duplicate content | counted as `duplicate`: `identical content already ingested` |
| replay | `sequence number already seen for this signed collector stream under a different event id (replay)` |

Request-level responses: 401 bad ingest token, 409 the store holds demo data, 413 body too large, 422 body not of the request shape, 429 rate limit, 503 storage failure (nothing from the request was stored).

## Integrity states

| State | Meaning |
|---|---|
| verified | signature checked with the source's key |
| unsigned | the source has no key (dev mode only for live events; always for the simulator) |
| invalid | signature present but wrong; dev mode keeps and flags it, secure mode rejects it |

## Derived events

| Event | Produced by | Meaning |
|---|---|---|
| `telemetry_gap` (category `collector`) | normaliser | a jump in a collector's sequence numbers; `missing`, `from_seq`, `to_seq`; may still be filled by late events |
| `collector_silent` | pipeline watchdog | a collector stopped sending heartbeats |
