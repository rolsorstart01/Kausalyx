# Kausalyx 1.0.0rc1 release notes

**Release candidate for v1.0, awaiting the owner's review.** All six release gates are met, some with documented limitations; see [V1_RELEASE_CHECKLIST.md](V1_RELEASE_CHECKLIST.md). The version becomes 1.0.0 only when the owner approves the tag.

**Depends on PR #2** (`claude/v0.2-reproducible-benchmark-latency`). This branch is built on PR #2's head `e27c264`; merge PR #2 first.

## Headline

- Held-out detection on the synthetic kxeval-4 benchmark, run once for the frozen detector: recall 0.787 (240/305), FPR 0.054 (53/973). All figures are synthetic; none measures real-world efficacy.
- Eight correctness defects and eight security findings from the v0.2 audit fixed, plus five defects found during v1 validation.
- Secure mode by default, demo and live data in separate stores, two-person isolation with a restated target.
- CI on Linux (Python 3.11 and 3.13), Windows and macOS test runs, a hardened Docker check, and a guard for frozen benchmark files.

## Detection and correlation

- Restart replays events in arrival order and incident ids stay stable through anchor events, so status and history stay attached to the right incident (D1).
- Late DNS answers are linked when they arrive; an answer after the connection never explains it (D2).
- Events within clock skew never get more strength than the same gap in order; symmetric edges point forward in event time; edges within skew are marked order-uncertain; same-host events allow only timestamp granularity (D3, D4).
- Process lineage points forward and names the parent (D5).
- Duplicates are refused across restarts using the database, not only an in-memory cache (D6).
- Repeated observations of one relationship count once (D7).
- One agent's own progression with bystanders is not raised as coordinated (D8).
- DNS endpoint profiles: shared infrastructure and fleet-wide names are weak evidence.

## Reconstruction and investigation

- Each edge carries its rule, events, evidence references, timestamps, strength and a plain explanation.
- Evidence classes on every statement: observed, correlated, inferred, suspected, unverified.
- A ten-section explanation and a telemetry completeness rating per incident.
- Timeline filters: agent, process, event type, time range, late arrivals.
- Lifecycle New, Investigating, Confirmed, Benign / false positive, Resolved, Reopened, with history. Confirming needs an admin and a verification note; benign needs a reason.

## Collector

- `hostwatch` flushes on Ctrl-Break on Windows, counts refused inspections in its heartbeat instead of skipping them silently, and matches name rules when a command line is hidden. psutil is now a runtime requirement.
- `hostwatch` excludes its own process tree, reads `/proc/<pid>/fd` on Linux when psutil is denied, flushes on SIGTERM, buffers through outages, counts dropped events, and reports capabilities and counters in heartbeats.
- Validated natively on Linux in one environment (unprivileged user, real agent process, 14 s outage with no loss). Validated on a Windows 11 workstation with a non-elevated token. Run 1 found two release-blocking defects: psutil was missing from the runtime install, and Ctrl-Break lost buffered events. After the fixes, run 2 passed 18 of 18 checks ([WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md)). macOS: unsupported.

## Backend, security and storage

- Replay protection: age limit, sequence replay check, persistent de-duplication (S1). Body size limit (S2). WebSocket connection cap, expiry, deleted-user check and lag close (S3). Bounded rate tables (S4). Constant-cost login for unknown users (S5). Append-only audit triggers (S6). Isolation TTL, one pending request per workload, restated workload id (S7). API docs hidden in secure mode (S8).
- WebSocket handlers no longer stall server shutdown (13.85 s → 0.16 s).
- Storage failures return 503 without SQL or paths; live updates only after commit.
- Admin CLI: `backup`, `verify`, `restore`, `retention`, `openapi`, `clear-demo`.
- Migrations 002–005 (arrival order, lifecycle, anchors, append-only audit) run at startup.

## Frontend

- No fabricated data: every number comes from the API; a banner appears when simulated events are present; missing values show "—" with an explanation.
- Investigation page: lifecycle controls and history, timeline filters, completeness panel, ten-section explanation, evidence labels, isolation approval that restates the workload.
- Agent Fleet page: collector health fields. Graph: evidence classes and order-uncertain marks.

## Performance (4 vCPU VM, single process)

Engine p50 0.09 ms per event; HTTP ingest p50 1.74 ms for one event; live WebSocket delivery p50 1.47 ms; batched ingest about 2,700–3,100 events/s; reads 1.4–4.7 ms p50. See [PERFORMANCE.md](PERFORMANCE.md).

## Upgrade notes

- **Secure mode is the default.** Set `KX_JWT_SECRET` (32+ characters) and `KX_COLLECTOR_KEYS` before upgrading, or start deliberately with `KX_MODE=dev`.
- Back up before upgrading. Migrations map v0.x statuses: open → new, contained → investigating, closed → resolved.
- A store that holds demo data now refuses live ingest. Use a separate database for demos.
- New variables: `KX_TOKEN_TTL_S`, `KX_MAX_EVENT_AGE_S`, `KX_MAX_BODY_BYTES`, `KX_ISOLATION_REQUEST_TTL_S`, `KX_WEBHOOK_SECRET`.

## Known limitations

Summarised in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). The most important: synthetic evaluation only; expected agent pipelines flagged as attacks; weak DNS-only chains; a poll-based collector; no token revocation; SQLite single process.
