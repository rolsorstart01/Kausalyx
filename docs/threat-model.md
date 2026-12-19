# Threat model

> For v1 see [v1/THREAT_MODEL.md](v1/THREAT_MODEL.md). This page describes v0.x and is kept for the record.

## What Kausalyx protects

- **Integrity of evidence.** If telemetry can be forged or silently dropped, the reconstruction is wrong.
- **Integrity of response.** Isolation must not be triggered by one compromised account, by a model, or against anything except authorised test workloads.
- **Confidentiality of secrets.** These are the JWT secret, collector keys, the ingest token, the analyst API key, SMTP settings and webhook secrets.
- **Honesty of output.** No claim of delivery, intent or detection that the evidence cannot back.

## Review, 2026-12-17

Severity is the impact if the threat is exploited, given the controls that existed before this review. Status is what holds now.

| # | Threat | Severity | Was | Now | Residual risk |
|---|---|---|---|---|---|
| 1 | **Forged telemetry from an unknown source.** Anyone with the ingest token could submit events under a source with no key; they were stored as `unsigned` and still correlated. | High | Accepted and labelled unsigned | **Fixed (opt-in).** `KX_REQUIRE_SIGNATURES=1` rejects live events from any source without a key in `KX_COLLECTOR_KEYS`. Tested. | Off by default, so the demo and simulator keep working. Turn it on in any real deployment. |
| 2 | **Compromised collector.** A collector holding a valid key can sign false events. | High | Not addressed | **Partly mitigated.** Keys are per source, so one compromised collector cannot sign as another. The out-of-process `hostwatch` collector keeps its key out of the agent processes it watches. Per-collector sequence numbers expose dropped events, and heartbeats expose a collector that went silent (`/api/collectors`, Agent Fleet page). | A compromised collector that keeps its heartbeat and sequence numbers going can lie. Only cross-checking against a second source (for example kernel audit) would catch it. Not built. |
| 3 | **Compromised agent suppresses its own telemetry.** | Medium | Gaps detected for the in-process audit hook | **Improved.** `hostwatch` runs outside the agent, so the agent cannot unhook it without host privileges. | An agent with host or root privileges can stop or kill the collector. That appears as a silent collector, not as an attack. |
| 4 | **JWT leaked through the WebSocket URL.** The token was passed as `?token=`, where it lands in proxy logs and browser history. | High | Token in query string | **Fixed.** The first WebSocket message carries the token. It is closed with 4401 if the token is missing or invalid within 5 s. Tested. | — |
| 5 | **API abuse and flooding through ingest.** | Medium | No rate limit | **Fixed.** Per-client-address limit, `KX_INGEST_RATE_PER_MIN` (default 600 requests per minute), returns 429. | In-memory and per process. Behind a proxy all clients share one address unless the proxy is trusted. No limit on login. |
| 6 | **Malicious metadata.** Deeply nested or huge JSON could exhaust memory or bloat the database. | Medium | Field count only | **Fixed.** Metadata larger than 8 KiB serialised is rejected. Tested. | — |
| 7 | **Prompt injection through telemetry into the analyst.** File paths, commands and DNS names are attacker-controlled. | High | Output was schema-checked and id-checked | **Hardened and evaluated.** Telemetry is wrapped in `<telemetry>` tags, and the system prompt marks it as untrusted data. Answers are rejected if they cite unknown event or relationship ids, or name a fleet agent outside the incident. Tested with a mocked model, and evaluated against llama3.2 with an injected "approved maintenance" claim (see [analyst-evaluation.md](results/analyst-evaluation.md)). | Wording that cites only real ids can still be misleading. The output is labelled untrusted and advisory. |
| 8 | **Model executes or triggers response.** | Critical | Not possible | **Unchanged: not possible.** The analyst has no tools. Its output is text that is stored and displayed. Isolation only goes through the two-person workflow and an explicitly configured adapter. | — |
| 9 | **Unauthorised response.** | Critical | Two-person rule; adapter `none` by default; lab adapter only stops PIDs the lab started | Unchanged and still tested | Two colluding admins. |
| 10 | **Privilege escalation inside Kausalyx.** Viewer to analyst to admin. | High | Role checks per endpoint | Unchanged and tested. The new `/api/collectors` endpoint is viewer read-only. | — |
| 11 | **Container breakout or excess privilege.** | High | Compose ran with defaults; not build-tested | **Fixed and verified.** Runs as uid 10001 with a read-only root filesystem, `cap_drop: ALL` (CapEff 0 checked in the running container), `no-new-privileges`, no Docker socket, and only `/data` and `/tmp` writable. | `hostwatch` needs host access by design and is deliberately not in Compose. Run it on the host, as a normal user where possible. |
| 12 | **Credential leakage.** | High | Secrets from env; generated passwords written to file with 0600 | Plus: Compose refuses to start without `KX_JWT_SECRET`; the analyst API key comes from env only and is never returned by the API. | `initial-credentials.txt` must be deleted after first use. |
| 13 | **Telemetry fields used for XSS.** | Medium | React escaping; strict CSP | Unchanged | — |
| 14 | **Tampering with the audit log.** | Medium | Hash chain | Unchanged | Someone with database write access can rewrite the whole chain. Ship it to append-only storage. |
| 15 | **False claims of notification.** | Medium | Provider-reported status only | Unchanged | `accepted_by_smtp` means relay acceptance, not proof of delivery to an inbox. |

## Fix priority for what remains

1. Turn on `KX_REQUIRE_SIGNATURES` by default outside demo mode (threat 1).
2. Add a login rate limit and token revocation (threat 5).
3. Cross-check against a second telemetry source for high-value hosts (threats 2 and 3).
4. Ship the audit log to append-only storage (threat 14).

## Review, 2026-12-18 (post-validation work)

| # | Threat | Change | Evidence | Residual risk |
|---|---|---|---|---|
| 1 | Forged telemetry from an unknown source | **Fixed by default.** `KX_MODE=secure` (the default) turns signature enforcement on; it needs a real `KX_JWT_SECRET`. `KX_MODE=dev` relaxes it and every relaxation is logged at startup, written to the audit log and returned by `/api/config`. | `test_secure_and_dev_modes_*`, `test_unsigned_sources_rejected_*` | Dev mode is still available; the UI and `/api/health` say which mode is running. |
| 1b | Forged or unsigned event claiming a **keyed** source | **Fixed (new).** Found during the Docker check: such events were stored as `invalid` and still correlated. In secure mode they are now rejected; the raw body is kept in `raw_ingest` as evidence. | `test_forged_or_unsigned_event_from_a_keyed_source_is_rejected_in_secure_mode`; Docker run: unsigned `hostwatch` event rejected, 67 signed events verified | Dev mode still stores them labelled `invalid`. |
| 2 | Collector loses events before sending | **Reported.** `hostwatch` counts events its HTTP emitter had to drop and reports them in the heartbeat (`dropped_unsent`). Late events that fill a reported sequence gap are reconciled instead of staying counted as loss. | `test_http_emitter_counts_events_it_had_to_drop`, `test_late_event_fills_a_reported_gap_*` | A collector that lies about its own counters is not detected. |
| 5 | Password guessing | **Fixed.** Login is throttled per address (5/min) and per account (10/min, across addresses). | `test_login_is_throttled_per_account_across_addresses` | In-memory, per process; resets on restart. No token revocation yet. |
| 6 | Malicious metadata | Plus a nesting limit of 4 levels. | `test_deeply_nested_metadata_is_rejected` | — |
| 7 | Prompt injection into the analyst | Telemetry can no longer close the `<telemetry>` block (`<` is escaped). Answers that claim an action was taken, call the incident benign or a false positive, or mention an IP or absolute path not in the evidence are rejected. Facts must cite events; hypotheses carry a confidence. | `tests/test_analyst.py` (15 tests); live evaluation in [analyst-evaluation-v2.md](results/analyst-evaluation-v2.md) | Misleading wording built only from real ids and real hosts still passes. |
| 12 | Secrets in errors | Creating a user no longer echoes database errors (duplicate user → 409, invalid input → 400 with the validation message). | `tests/test_api.py` | — |

Fix priority now: token revocation; cross-checking collectors against a second source; append-only audit storage.

## Out of scope

Kausalyx does not sandbox agents, block actions in-line or monitor the kernel. It reconstructs and recommends. Containment is a separate, authorised system behind the adapter interface.
