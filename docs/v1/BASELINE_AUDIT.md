# Kausalyx v1 baseline audit (Phase 0)

Written 2026-12-18 before any v1 code change. Base: PR #2 head `e27c264` (branch `claude/v0.2-reproducible-benchmark-latency`), which sits on `main` at `16b8d11` (PR #1 merged). Every figure below was measured on this machine from that commit unless it says otherwise. Documentation was checked against the code, not taken on trust.

## 1. Repository state

| Item | State (verified) |
|---|---|
| `main` | `16b8d11`, merge of PR #1 (post-validation work). |
| PR #1 | Merged 2026-12-18 08:47 UTC. |
| PR #2 | Open, unmerged, head `e27c264`. Contains kxeval (benchmark v3), the late-event window fix, incremental rescoring, hostwatch batching, v0.2 reports and the temporal-direction fix (`f0e0999`). |
| CI | None. No `.github/workflows`. |
| Tests | 89 backend + 24 benchmark = **113 passing** (`pytest -q` in `backend/` and `benchmark/`, Python 3.13, 15 s + 1 s). |
| Frontend | Builds (`tsc -b && vite build`, 337 kB JS). No frontend tests. `oxlint` configured, not wired to anything. |
| Docker | `Dockerfile` (non-root uid 10001) and `docker-compose.yml` (read-only root, `cap_drop: ALL`, `no-new-privileges`, no Docker socket, port bound to 127.0.0.1). Not rebuilt in this audit (no Docker daemon in this environment). |

## 2. Architecture as implemented

```
collector.py (in-process audit hook) ─┐
hostwatch.py (psutil poller)        ──┼─ POST /api/ingest (ingest token, per-source HMAC) ─┐
simulator.py (demo, labelled)       ──┘                                                     │
                                                                                            ▼
 normalize.py (adapters, schema, dedup LRU, future-timestamp check, sequence gaps)
   → pipeline.py (watchdog for silent collectors, incident tracking KX-NNNN)
   → correlation.py (scoring, 9 relationship rules, union-find clusters, classification)
   → service.py (SQLite persistence, WebSocket hub, notifications, workflow)
   → reconstruct.py / graph.py / reports.py / analyst.py (views)
   → api.py (FastAPI REST + WebSocket, JWT roles viewer < analyst < admin)
   → frontend/ (React: Command Centre, Fleet, Events, Graph, Investigation, Reports, Config)
```

- The correlation engine is in memory. SQLite holds events, raw ingest, incident workflow, users, notifications, config and a hash-chained audit log. On start the service replays every stored event through a fresh engine.
- Single process, single SQLite connection guarded by an `RLock`, WAL mode. One migration (`001_init.sql`).
- The benchmark (`benchmark/kxeval`) is layered: world, scenarios, events/ground truth, datasets, detector runner (`detect.py`, the only module that imports `kausalyx`), scorer, reports. AST tests enforce the import boundaries.

## 3. Verified functionality

| Claim | Verified how | Result |
|---|---|---|
| Temporal-direction fix leaves no edge pointing backwards beyond clock skew | New audit script over all 200 dev runs: 53,593 edges | **0 edges** with `ts(b) < ts(a) − 30 s`. Claim holds. |
| Dev and val results reproduce | `kxeval bench dev/val` on `e27c264`, then `kxeval repro` against the committed prediction files | **Identical** apart from wall-clock timing. |
| 113 tests pass | Ran both suites | Pass. |
| Secure mode is the default | `config.py`: `KX_MODE` defaults to `secure`; without `KX_JWT_SECRET` start-up raises; secure mode requires signatures and refuses future-timestamp replay | Holds. In secure mode with no `KX_INGEST_TOKEN`, ingest is disabled (fails closed). |
| Split separation | `kxeval verify dev` regenerates and matches the manifest; per-split RNG namespaces; held-out families only in `test`; runner refuses `test` without `--final` and records it in the ledger | Holds. The kxeval-3 `test` split has been used three times (original, v0.1, v0.2) and is **retired from held-out status**. |
| Dual approval for isolation | `response.py`: requester cannot decide their own request; decision endpoint requires admin; only `none`/`simulated`/`lab` adapters exist | Holds. |
| Audit log is hash-chained | `db.audit` / `verify_audit_chain` | Holds, but see S6: nothing stops a row being deleted or rewritten with a recomputed chain. |

Measured on `e27c264` (synthetic data, not real-world efficacy):

| split | recall | precision | F1 | FPR | median / p90 / p95 latency |
|---|---|---|---|---|---|
| dev (200 runs) | 0.892 (91/102) | 0.746 | 0.812 | 0.092 (31/336) | 231.8 / 2337.0 / 2751.7 s |
| val (200 runs) | 0.885 (92/104) | 0.742 | 0.807 | 0.098 (32/327) | 193.5 / 1282.7 / 2350.9 s |

The figures quoted in the brief (recall 0.801, FPR 0.095, median 213 s) are the kxeval-3 **test** figures of the freeze commit `bd8155b`, not of `e27c264`, and that test split is consumed.

Processing cost on this machine (dev, 237,417 delivered events): 131 µs per event end to end in the benchmark loop (normalise 41, score 43, relate 26, rescore 10, merge 3.5 µs), worst single event 183 ms.

## 4. Known defects

Severity: **C** critical (wrong evidence or wrong incident), **H** high, **M** medium, **L** low.

### Correctness

| # | Sev | Defect | Evidence |
|---|---|---|---|
| D1 | C | **Restart changes incidents.** Live ingest processes events in arrival order; `Service.rebuild` replays them `ORDER BY ts`. Late events therefore correlate differently after a restart, and incident ids (`KX-NNNN`, numbered in creation order) can be assigned to different clusters, so stored workflow status, assignee and confirmation can attach to the wrong incident. | `db.iter_events`, `pipeline._track`. |
| D2 | H | **Late DNS is never reconciled.** `dns_resolution` is only evaluated when the *connection* arrives. A DNS answer delivered after the connection it explains is indexed but never linked. (The v0.2 fix correctly stopped the *reverse* edge; it did not add the forward one.) | `correlation._relate` rule 3. |
| D3 | H | **Within-skew negative gaps get full strength.** 458 of 53,593 dev edges have `dt < 0` (all within 30 s). `_decay` clamps negative gaps to zero, so these edges get the rule's full weight, more than the same gap would get in the right order. For symmetric rules (shared resource/endpoint, credential reuse, co-located, sequence similarity) the edge also keeps arrival order instead of event order. | Edge audit: credential_reuse 46, dns_resolution 167, followed 133, shared_resource 60, shared_endpoint 27, colocated 14, data_handoff 7, permission_enables 3, sequence_similarity 1. |
| D4 | M | Clock-skew tolerance is applied between events **on the same host**, which share a clock. A same-host DNS answer timestamped up to 30 s after a connection can still "explain" it. | `_in_time_order`, `_not_after`. |
| D5 | M | `process_lineage` may point from a later parent-process event to an earlier child event (structural direction kept, decayed on `|dt|`). PID reuse within the 4 h identity window can create false lineage. | `_rel` comment, rule 4. |
| D6 | H | **Duplicate ingestion is not idempotent in the engine.** De-duplication is an in-memory LRU of 50,000 ids and content hashes. After eviction (or a restart: content hashes are not restored, ids beyond 50,000 fall out) a re-sent event is processed again: indices get a second entry and the agent's token sequence is corrupted, while the DB silently ignores the row (`INSERT OR IGNORE`). | `normalize.py`, `service._after_ingest`. |
| D7 | H | **Repeated observations are counted as independent evidence.** Cluster evidence is a noisy-OR over every edge. Ten `shared_resource` edges between the same two agents on the same config file push evidence to 1.0, although they are one relationship observed ten times. | Audit-sweep diagnosis below. |
| D8 | H | **Single-agent progressions are raised as coordinated.** `single_agent_stages` is computed and the code comment says one agent alone showing the whole progression should not make a chain, but the classification never uses it. | `_rescore`. |
| D9 | M | A weak link can pull a large unrelated cluster in (union-find merges on any kept edge ≥ `min_edge` 0.20). No cap or explanation of which edge caused a merge. | `_merge`. |

### Detection quality (dev, `e27c264`)

| # | Weakness | Root cause found |
|---|---|---|
| Q1 | dns_staging recall 5/9 (misses in clean runs too) | `dns_resolution` decays with τ = 600 s from weight 0.6: a hand-off gap above ~650 s falls below `min_edge`. External endpoints all share one rarity family (`net:ext`), so rarity cannot tell a never-seen drop site from a CDN. |
| Q2 | audit_sweep FPR 11/14 | The auditor alone shows collection → staging → egress (D8); other agents join through many weak `shared_resource` edges on config files the operator normally reads (D7). |
| Q3 | shared_dataset FPR 15/17 | Raised by the partial-chain path (hand-off then impact): readers read the producer's files, then run a tool outside the warm-up allow-list, which counts as an "impact". A generic allow-list finding is treated like egress or sensitive access. |
| Q4 | collector_outage recall 8/13 | Chains that straddle a declared outage decay away; the outage is not used. |

### Security weaknesses

| # | Sev | Weakness |
|---|---|---|
| S1 | H | Signed events can be **replayed** once their id leaves the 50,000-entry LRU or after a restart (no age limit on past timestamps; stale sequence numbers are accepted). |
| S2 | M | No request-body size limit beyond 5,000 events per request; each event is bounded by the schema, but the raw body is parsed before validation. |
| S3 | M | WebSocket: no connection limit; token expiry not enforced after connect; user deletion not checked; a slow client is dropped from the hub **silently**: its socket stays open and receives nothing more. |
| S4 | M | Rate-limit and login-failure dictionaries grow without bound per client address. |
| S5 | L | Login does not run a password hash for unknown users (timing difference reveals valid usernames). |
| S6 | M | Audit log rows can be updated or deleted by anything with database access; the hash chain detects a broken chain but a full rewrite is undetectable, and there is no SQL-level guard. |
| S7 | M | Isolation requests never expire, duplicate pending requests for the same workload are allowed, and the decision does not restate the target (risk of approving the wrong request). |
| S8 | L | `/docs` and `/openapi.json` are served unauthenticated (schema only, no data). |

### Product and documentation

| # | Issue |
|---|---|
| P1 | Incident lifecycle is `open/investigating/contained/closed`; the v1 brief requires New, Investigating, Confirmed, Benign/False positive, Resolved, Reopened, with a status history. |
| P2 | No per-incident telemetry-completeness view: gaps are listed as text in `unobserved`, but the investigator cannot see which collectors were dark, whether DNS was observable, or which events arrived late. |
| P3 | Graph edges carry evidence ids and an interpretation, but there is no explicit observed / correlated / inferred class per edge, and no flag for order uncertainty. |
| P4 | `docs/architecture.md` says the WebSocket takes the JWT as a query parameter; the code (correctly) takes it as the first message. It also says analysts can decide isolation; the code requires admin. |
| P5 | No backup/restore procedure or test; no retention policy; no OpenAPI document in the repo. |
| P6 | The AI analyst failed strict grounding (0/12 with llama3.2 3B). It is off unless `KX_ANALYST_MODEL` is set, with a deterministic fallback. |

### Collector

- `hostwatch` (psutil polling) was exercised on Windows (v0.1) and in unit tests on Linux; **native Linux collection is not validated**. It cannot see DNS, sees file reads only while a handle is open, and misses processes shorter than the poll interval. The in-process `collector.py` audit hook sees DNS (`socket.getaddrinfo`) but only inside Python agents.
- Heartbeats carry a capability manifest, counters and sequence numbers; the server tracks last-seen and gap counts per collector instance.

## 5. Benchmark methodology (as found)

- kxeval-3: dev 200, val 200, test 400 runs; per-split RNG namespaces; 9 telemetry conditions; held-out-only families in test; manifests committed; ledger for test runs.
- Ground truth comes from scenario tags, not from the detector. The scorer never imports the detector.
- Shared assumptions and blind spots: one author wrote world, scenarios, detector and protocol; all telemetry is synthetic; background activity is simpler than real fleets; the detector's own vocabulary (`file_write`, `dns_query` …) is the generator's wire format.
- **kxeval-3 test is consumed.** v1 needs a new dataset version with a test split generated and frozen before detector development starts.

## 6. Technical debt

- `correlation.py` (750 lines) mixes rules, clustering, scoring and labelling; acceptable, but every rule's temporal behaviour is implicit.
- Rarity for network/DNS is computed on a coarse family (`net:ext`), which throws away the information DNS correlation most needs.
- Single SQLite connection with per-statement autocommit; ingest commits per event (about 0.4 ms of 2 ms per event in the v0.2 stress profile).
- `Service.agents()` aggregates the whole `events` table on every call (`MAX(body)`), which will not scale.
- No frontend tests; no CI; Docker build not exercised automatically.

## 7. Priority ranking for v1

1. D1 restart consistency, D6 duplicate idempotence, D3/D4/D5 ordering and strength (correctness).
2. S1 replay, S3 WebSocket, S6 audit protection, S7 containment safeguards (security).
3. D2/Q1 DNS correlation with late-DNS reconciliation (detection).
4. D7/D8/Q2/Q3 false positives from audits and shared data (detection).
5. P2/P3 completeness and evidence classes; P1 lifecycle (explainability).
6. P5 backup/restore, retention, OpenAPI; CI (reliability, release).
7. Collector validation on native Linux and Windows.
8. Frontend changes for the above.
9. AI analyst: keep experimental and off by default unless it passes evaluation.

Major architectural changes are not justified by this audit: the in-memory engine plus SQLite fits a single-node deployment of tens of agents. Changes stay inside the existing modules.
