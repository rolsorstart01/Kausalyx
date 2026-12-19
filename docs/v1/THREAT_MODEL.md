# Threat model (v1)

This extends [../threat-model.md](../threat-model.md) (reviews of 2026-12-17 and 2026-12-18) with the v1 security findings S1–S8 from [BASELINE_AUDIT.md](BASELINE_AUDIT.md) and the defects found during v1 validation. Controls are described in [SECURITY_MODEL.md](SECURITY_MODEL.md).

## Assets

Evidence integrity; response integrity; secrets (JWT secret, collector keys, ingest token, analyst API key, SMTP and webhook settings); honest output.

## Attackers considered

1. Someone on the network who can reach the API but has no credentials.
2. A holder of the ingest token without a collector key.
3. A compromised collector, holding its own key.
4. A compromised AI agent that is being watched, including one that writes attacker-controlled strings into telemetry.
5. A Kausalyx user with a low role trying to escalate, or one admin acting alone.
6. Someone with read access to logs, browser history or the frontend bundle.

Out of scope: an attacker with root on the Kausalyx host or write access to its database file; kernel-level evasion of a host collector; denial of service beyond simple request limits.

## v1 findings and status

| # | Finding (baseline) | Severity | v1 status | Evidence |
|---|---|---|---|---|
| S1 | Signed events could be replayed after leaving the 50,000-entry cache or after a restart | High | **Fixed.** De-duplication by id and content is checked against the database; events older than `KX_MAX_EVENT_AGE_S` are refused; a sequence number already seen under another id is refused as a replay. | `test_v1_backend.py` replay and restart tests |
| S2 | No request body limit; body parsed before validation | Medium | **Fixed.** `KX_MAX_BODY_BYTES` (8 MiB) enforced while streaming the body; 413. | body-limit test |
| S3 | WebSocket: no connection cap, no expiry after connect, deleted users kept, slow clients silently dropped | Medium | **Fixed.** 64 connections; closes with 4401 on expiry or deleted user; slow clients closed with 4409; token as first message. Shutdown stall found by profiling also fixed. | WebSocket tests; [PERFORMANCE.md](PERFORMANCE.md) |
| S4 | Rate-limit tables grow without bound | Medium | **Fixed.** Tables are bounded; idle keys dropped first. | rate-table test |
| S5 | Login timing reveals valid usernames | Low | **Fixed.** Unknown users cost a dummy scrypt check. | auth test |
| S6 | Audit rows can be updated or deleted through the app's connection | Medium | **Mitigated.** Triggers refuse UPDATE and DELETE on `audit_log`; the hash chain detects partial edits. A full rewrite by someone with file access is still possible. | migration 005 test |
| S7 | Isolation requests never expire; duplicate pending requests; decision does not restate the target | Medium | **Fixed.** TTL (`KX_ISOLATION_REQUEST_TTL_S`), one pending request per workload, approval must restate the workload id, and approval is refused if the workload is no longer in the incident. | `test_v1_backend.py` isolation tests |
| S8 | `/docs` and `/openapi.json` served without authentication | Low | **Fixed.** Not served in secure mode. | API test |

## Defects found during v1 validation

| Defect | Impact | Fix |
|---|---|---|
| `hostwatch` matched its own process and parent shell | Collector noise attributed to watched agents | Own pid and ancestors are excluded |
| `psutil` AccessDenied hid file reads on Linux | Reads by other users' processes were silently missed | Falls back to `/proc/<pid>/fd` and `fdinfo` |
| WebSocket handlers kept the server from stopping (13.85 s) | Slow restarts, held sockets | Handler watches `receive()`; shutdown 0.16 s |
| `hostwatch` lost buffered events on SIGTERM | Events from the last second before a stop were lost | SIGTERM handler flushes, exit 0 |
| Demo and live events could share a store | Simulated events could be read as real | Store-level separation; 409 on mixing |
| Store-kind check outside the write lock (code review) | A live request racing a demo or reset could mix data or lose live events | Re-checked under the write lock in `Service.ingest` and `Service.reset` |
| Early timer wake kept an expired live session open (Windows CI) | A session could outlive its token by a keep-alive | Ping only on the keep-alive tick |
| Ctrl-Break killed `hostwatch` without a flush (Windows run) | Buffered events lost on a Windows stop | SIGBREAK handler; tested on Windows |
| Refused inspections skipped silently (Windows run) | Missing telemetry looked like no activity | Counted in the heartbeat (`counters.denied`) |

## Residual risks (accepted for v1, documented)

| Risk | Why accepted | Plan |
|---|---|---|
| No token revocation | Short token lifetime limits exposure; single-process deployment | v1.1 |
| A compromised collector that keeps sending heartbeats and sequence numbers can lie | Needs a second independent source per host | v1.1+: cross-check with kernel audit |
| An agent with root on its host can stop `hostwatch` | Appears as a silent collector, not as an attack | Run the collector under a separate account |
| Two colluding admins can approve isolation | Inherent to a two-person rule | Adapter `none` by default; no real-infrastructure adapter in v1 |
| Audit log rewrite with file access | Needs external append-only storage | Document; v1.1 export |
| Rate limits are per process and in memory | Single-process deployment | Put a rate-limiting reverse proxy in front |
| AI analyst wording built only from real ids can still mislead | Output is advisory and labelled | — |
| A weak edge can merge large unrelated clusters (D9) | Not fixed in v1; affects precision, not security | v1.1 |
