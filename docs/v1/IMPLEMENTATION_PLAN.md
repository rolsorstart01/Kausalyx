# Kausalyx v1 implementation plan

Written 2026-12-18 after [BASELINE_AUDIT.md](BASELINE_AUDIT.md). Branch `claude/kausalyx-v1`, based on PR #2 head `e27c264`. **This branch depends on PR #2 being merged first**; if PR #2 changes, work stops and the branch is reconciled before continuing.

Rules that apply to every milestone: develop on `dev`, choose settings on `val`, run the new held-out `test` split once on the frozen detector, never tune on it. Every detector change is measured on dev and val and recorded in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md). Every milestone ends with its tests, a diff review and its own commit(s).

## M0 Baseline (done)

Audit, test run, dev/val reproduction, edge-direction audit. Deliverable: `BASELINE_AUDIT.md`, this plan.

## M1 Benchmark kxeval-4 and a fresh frozen test split

- **Objective.** A new dataset version whose test split is generated and its manifest committed *before* any v1 detector change, with the scenario coverage the brief asks for.
- **Files.** `benchmark/kxeval/{scenarios,events,datasets}.py`, `benchmark/datasets/kxeval-4/*.manifest.json`, `docs/v1/BENCHMARK_PROTOCOL.md`.
- **Approach.** New `DATASET_VERSION = kxeval-4`, new RNG namespaces. kxeval-3 code paths stay reproducible (version switch). New families and conditions, written before looking at detector output on them:
  - positives: `dns_late_relay` (DNS answer delivered after the connection), `dns_shared_infra_relay` (drop site on an address that also serves a common domain), `audit_identity_abuse` (the declared audit identity is used in an exfiltration chain);
  - negatives: `scheduled_audit` (sweep by an operator-declared audit identity), `cdn_reuse` (many agents reach a shared address under different names), `dataset_publish` (one writer, many readers, readers then run their usual jobs), `dns_retry` (duplicate DNS answers);
  - conditions: `dns_late` (DNS telemetry delayed 30–600 s behind connections, as with resolver-log collection), `clock_skew_heavy` (±60 s per host).
  - operator context in each stream (`context.maintenance_agents`): what an operator would declare in configuration. The undeclared `audit_sweep` family stays unchanged.
- **Tests.** Existing kxeval independence and leakage tests extended to kxeval-4; manifest verification; no family names in streams.
- **Acceptance.** `kxeval verify all` passes for kxeval-3 and kxeval-4; test manifest committed in its own commit before M2.
- **Risks.** Same author for generator and detector (documented). New families may encode the fix's assumptions; mitigated by adversarial families (`audit_identity_abuse`, `dns_shared_infra_relay`) that punish over-broad suppression.

## M2 Correctness

- **Objective.** Fix D1, D3–D6, D9.
- **Files.** `correlation.py`, `service.py`, `db.py`, `migrations/002_*.sql`, tests.
- **Approach.**
  - Persist arrival order (`events.ingest_seq`) and replay in arrival order; existing databases get `ingest_seq` from `rowid` (insertion order). Incident-id assignment becomes reproducible across restarts.
  - Engine `ingest` is idempotent by `event_id`; the service checks the `events` table (authoritative) before processing, so LRU eviction and restarts cannot re-correlate an event.
  - Symmetric rules orient strictly by event time; directional rules (hand-off, permission, DNS, followed) may cross a negative gap only within skew, decay on `|dt|`, and carry `order_uncertain: true`.
  - Skew tolerance only between different hosts; same-host tolerance 1 s (timestamp granularity).
  - `process_lineage` oriented by event time with parent/child recorded in evidence.
- **Tests.** Regression tests for each defect, including a restart test with late events and a re-sent event after LRU eviction.
- **Acceptance.** Edge audit: 0 negative-dt edges except `order_uncertain` within-skew directional ones; restart reproduces identical incidents; dev/val within noise or better.

## M3 DNS correlation

- **Objective.** D2, Q1 without permitting backwards edges.
- **Approach.** Separate indices for connections by IP; when a DNS answer arrives, link it forward to already-ingested connections to its addresses that happened after it (late-event reconciliation, bounded by the window and `late_tolerance_s`). Per-fleet endpoint baseline: how many agents resolved each name and reached each address during warm-up. Names/addresses unseen in the baseline and resolved by one agent get the identity horizon (rare value, like a file); common ones keep the short decay. An address that answers for several unrelated names, or that many agents already reach, is treated as shared infrastructure and gets weak weight. Edge evidence records `delivery: late_dns` and `shared_infrastructure`.
- **Tests.** Normal sequence, delayed DNS, delayed connection, duplicate answers, many agents resolving one name, shared infrastructure, reused IP, clock skew, missing DNS, DNS outside the window.
- **Acceptance.** dns families improve on dev/val; status_probe_burst / cdn_reuse FPR does not rise beyond its Wilson interval.

## M4 False-positive reduction

- **Objective.** D7, D8, Q2, Q3 without raising thresholds.
- **Approach.**
  - Evidence per relationship *group* (agent pair × rule × shared value) uses the strongest observation, not a noisy-OR over repeats; the breakdown lists groups.
  - Coordination requires the cross-agent part to matter: SUSPECTED needs either a progression across agents beyond what the strongest single agent shows alone, or an observed identity link followed by a consequential impact on the receiving side.
  - Impacts are tiered: consequential (unusual egress, sensitive data, privilege grant, cross-sandbox process, credential outside its owners, execution of a handed-off file, explicit deny violation) versus boundary notes (unlisted tool or path). The partial-chain path needs a consequential impact.
  - Declared maintenance agents (`engine.maintenance_agents`, admin-only, audited, default empty): their co-access links are labelled and down-weighted; identity links and impacts are never suppressed, so abuse of an audit identity still raises.
- **Acceptance.** audit_sweep and shared_dataset FPR fall on dev and val; recall on staged_exfil, fanout_exec and partial_chain stays within its Wilson interval.

## M5 Telemetry completeness and evidence classes

- Per-incident completeness: collectors involved, gaps and silences in the incident window, late-arriving events (arrival − event time), declared capabilities (e.g. DNS not observable), with a coarse completeness rating that is explained, not a probability.
- Every edge gets `evidence_class` (`observed` / `correlated` / `inferred`) and `order_uncertain`; nodes are observed events only.
- Confidence statement in reconstruction explains which groups contributed.

## M6 Reconstruction and lifecycle

- Structured explanation with the ten sections the brief lists; classification words: observed, correlated, inferred, suspected, unverified.
- Lifecycle `new → investigating → confirmed | benign → resolved → reopened`, table `incident_status_history`, migration mapping (`open→new`, `contained→investigating` with containment kept, `closed→resolved`). Confirm stays admin-only with a verification note.
- Graph/timeline consistency test: every graph event node appears in the timeline and vice versa; every edge endpoint is a node.

## M7 Telemetry integrity and collector reliability

- Reject events older than `KX_MAX_EVENT_AGE_S` (default 7 days) in secure mode; reject a signed event whose sequence number was already seen (replay) with a clear reason; request size limit middleware; bounded rate-limit tables.
- Collector health: heartbeat age, queue depth, delivery failures, reconnect state, version, from hostwatch counters.
- Validate hostwatch natively on Linux (this environment) and on Windows (user's machine) where possible; record exactly what ran where.

## M8 Backend and data

- WebSocket: connection cap, token expiry, close with a reason when a client falls behind (client reloads state), message validation.
- Ingest in one transaction per request; pagination on events and incidents; consistent error bodies.
- `python -m kausalyx.admin backup|restore|retention|openapi` with tests; OpenAPI exported to `docs/v1/openapi.json`.
- SQLite stays: target is a single node, tens of agents, up to ~10^6 stored events. PostgreSQL is not justified by measurements.

## M9 Security hardening

- SQLite triggers forbid UPDATE/DELETE on `audit_log`; login runs a dummy hash for unknown users; isolation requests expire (default 1 h), one pending request per workload, approval must restate the workload; `/docs` disabled in secure mode (OpenAPI still exported).
- Audit entries for collector registration, retention and backup actions.

## M10 AI analyst

- Stays optional and experimental, off unless configured. Add any missing failure-mode tests (timeout, unavailable, invalid JSON, injection, fabricated ids/process names/relationships). Do not claim reliability.

## M11 Frontend

- Lifecycle controls and history; timeline filters (agent, process, type, time range, late arrivals); edge classes and order uncertainty on the graph; completeness panel; collector health fields; no fake data, no dead controls.

## M12 CI

- GitHub Actions: backend tests, benchmark protocol tests, frontend type-check/lint/build, migration test, secure-config check, Docker build, `pip-audit` and `npm audit` (non-blocking report), a manual/weekly dev+val benchmark job. Never the held-out split.

## M13 Validation and documentation

- dev/val reports for every accepted change; freeze; one held-out run on kxeval-4 test; performance profile; docs/v1 set, README, release notes, known limitations, release checklist with gate status.

## Dependencies

M1 before M2–M4 (test split frozen first). M2 before M3/M4 (ordering semantics). M5/M6 depend on M2–M4's edge fields. M11 depends on M5/M6/M8 APIs. M13 last.
