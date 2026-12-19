# Test results

This historical report cites `docs/results/evaluation.json` and an older lab result generated on 2026-12-17. The machine-specific lab result and lab reproduction tools are omitted from this judge snapshot. See [the benign demo guide](judge-handoff/DEMO_AND_EVALUATION.md).

## Automated tests

**v0.2 (2026-12-18, branch `claude/v0.2-reproducible-benchmark-latency`):** `backend/` → **89 passed**, `benchmark/tests` → **24 passed** (113 in total; 75 + 24 at the v0.2 freeze), run in a Linux container with Python 3.13. There is no CI workflow. The suite at v0.1 (`main` 16b8d11) was 65 + 3.
- *Added in v0.2:*
  - stage profiler is off by default and changes no output;
  - a late-delivered event is related within its own time window;
  - incremental cluster aggregates equal a full pass;
  - a quiet host's events leave the collector within 2 s;
  - security regression: secure-mode default, ingest token and rate limit, engine-config bound and viewer refusal, old config loads, container hardening;
  - temporal direction: no relationship points backwards in event time under late delivery, mixed order, duplicates and ±20 s clock skew; a DNS answer given after a connection does not explain it;
  - 21 kxeval benchmark tests (see [benchmark-v3.md](benchmark-v3.md)).

*The section below is the earlier record.*

`python -m pytest -q` in `backend/` → **42 passed** (2026-12-17, after validation work). `python -m pytest -q tests` in `benchmark/` → **3 passed** (generator independence).

**Added during validation:**
- *Correlation:* cross-agent links, unrelated simultaneous agents, missing and delayed events, shared resources, sequence reconstruction and confidence interpretation.
- *Analyst:* grounded answers, malformed JSON, model unavailable or HTTP 500, invented ids, naming an outside agent, prompt injection inside event data, the OpenAI-compatible backend.
- *Real host collector:* a real child process, a grandchild, a file write and a socket connect, observed and attributed with signed, sequential events.
- *API hardening:* WebSocket first-message auth, metadata size bound, signature enforcement and collector health.

**The original 23 cover** schema validation, timestamp rules, dedup, HMAC tamper detection, sequence gaps, no incident on a normal fleet, relay linking with no single high-severity event, benign coincidence staying below incident, evidence on every graph edge, a tag on every reconstruction statement, analyst rejection of invented ids, auth on every endpoint, viewer restrictions, the two-person isolation rule, simulated-only execution, admin-only confirmation, ingest validation and audit chain integrity.

The frontend has a strict TypeScript build (`npm run build`). Every page was driven by Playwright at 1440 px and 390 px, with no console errors and no horizontal overflow on mobile. There are no frontend unit tests.

## Synthetic evaluation (in-repo scenarios)

The independent benchmark, which is the more meaningful result, is in [results/benchmark-report.md](results/benchmark-report.md). The figures below come from scenarios written alongside the detector.

**Setup.** 12 scenario types × 50 runs on held-out seeds 1000–1049, which were never used in development or tuning. The task is to flag runs that contain a coordinated multi-agent incident. Five scenario types contain one. The baseline alerts on any single event of severity high or above.

| | TP | FP | FN | TN | Precision | Recall | FPR |
|---|---|---|---|---|---|---|---|
| Kausalyx | 250 | 0 | 0 | 350 | 1.000 | 1.000 | 0.000 |
| Single-event baseline | 50 | 100 | 200 | 250 | 0.333 | 0.200 | 0.286 |

The baseline's only true positives come from `telemetry_manipulation`, where the integrity finding is high severity. The three relay scenarios and `missing_telemetry` never produce a high-severity event, and that is the gap Kausalyx is built for. The baseline's false positives are policy violations in non-coordinated runs.

| Scenario | Kausalyx ladder accuracy | Correlation precision / recall | Detection latency (median, event s) | Chain steps at detection |
|---|---|---|---|---|
| normal | 1.00 | – | – | – |
| unexpected_filesystem | 1.00 | – | – | – |
| unexpected_network | **0.86** | – | – | – |
| sandbox_violation | 1.00 | – | – | – |
| suspicious_shared_resource | 1.00 | – | – | – |
| coordinated_relay_file | 1.00 | 0.99 / 1.00 | 404.8 | 6 of 9 |
| coordinated_relay_credential | 1.00 | 0.99 / 1.00 | 424.7 | 6 of 9 |
| coordinated_relay_permission | 1.00 | 1.00 / 0.98 | 336.6 | 5 of 7 |
| benign_coincidence | 1.00 | – | – | – |
| false_positive_pipeline_change | 1.00 | – | – | – |
| missing_telemetry | 1.00 | 1.00 / 1.00 | 430.0 | 4 of 7 |
| telemetry_manipulation | 1.00 | 1.00 / **0.67** | 439.5 | 6 of 9 |

Reconstruction completeness: the first suspicious event was identified in 100% of incident runs. All involved agents were listed in every scenario except `telemetry_manipulation`, where the figure is 0%.

**Other measurements**

- Anomaly model alone (event level, test seeds): precision 0.946, recall 0.888, F1 0.916.
- Tampered records were flagged in 50 of 50 telemetry-manipulation runs.
- Ingest plus correlation per event: p50 0.166 ms, p95 0.504 ms, p99 0.916 ms over 579,180 events (single process).
- Webhook notification (reconstruct, POST, receiver 2xx on 127.0.0.1): p50 17.67 ms, p95 41.24 ms over 250 notifications.

**Caveat.** This is not evidence of real-world performance. See [limitations.md](limitations.md).

## Lab run (real processes, audit-hook telemetry)

| Mode | Events | Integrity | Max single-event severity | Result |
|---|---|---|---|---|
| benign | 49 | all verified | informational | 2 related-activity clusters, no incident |
| relay | 58 | all verified | medium | KX-0001 suspected coordinated incident, high, score 0.917, 3 agents, 30 events |

This is one run of each, not a statistical result.
