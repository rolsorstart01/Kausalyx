# v1.0 release checklist and gate status

Status of the `claude/kausalyx-v1` branch, version `1.0.0rc1`. **Verdict: all six gates are met, some with documented limitations. The candidate is ready for the owner's review.** v1.0 is tagged only after review, with the owner's explicit approval, and after PR #2 and then this PR are merged. Gate D was closed on 2026-12-19 by a validation run on the owner's Windows workstation (see [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md)). The first run failed and found two release-blocking defects; they were fixed and the second run passed.

The branch depends on PR #2 (`claude/v0.2-reproducible-benchmark-latency`, head `e27c264`). Merge PR #2 first.

Classifications: **Blocking**, **Acceptable documented limitation** or **Deferred to v1.1**.

## Gate A: Correctness. Met

| Criterion | Status | Evidence |
|---|---|---|
| All relationship rules have documented temporal behaviour | Met | [CORRELATION_RULES.md](CORRELATION_RULES.md): window, decay, direction and skew per rule |
| No unexplained backwards-directed edges | Met | Direction fixes for D3, D4, D5; `benchmark/tools/edge_audit.py` checks a whole split for edges pointing backwards beyond the skew; edges within the skew are marked order-uncertain in the UI |
| Clock-skew behaviour is tested | Met | `test_v1_correctness.py`; benchmark conditions `clock_skew_heavy`, `host_lag` |
| Late telemetry is handled explicitly | Met | Late DNS reconciled (D2); late events fill reported gaps; timeline filter for late arrivals |
| Duplicate events are safe | Met | Database-backed de-duplication across restarts (D6); `duplicates` condition 33/37 on test |
| Graph and timeline remain consistent | Met | Both are built from the same reconstruction; restart replays arrival order (D1) |
| No known critical correctness defect remains | Met | D9 (weak edge can merge large clusters, severity Medium) remains: **Deferred to v1.1** |

## Gate B: Detection quality. Met, with documented weaknesses

| Criterion | Status | Evidence |
|---|---|---|
| DNS correlation has been evaluated | Met | DNS families on dev, val and test; weak: dns_tunnel_relay 8/22, dns_shared_infra_relay 3/26. **Acceptable documented limitation**; improvement **deferred to v1.1** |
| Benign audit sweeps evaluated | Met | audit_sweep 1/31, scheduled_audit 0/13, ir_sweep 2/25 flagged on test |
| Shared-resource false positives evaluated | Met | shared_dataset 3/24, bulk_sync 3/23, config_rollout 2/25 on test |
| Missing telemetry evaluated | Met | lossy 17/26, collector_outage 23/30, dns_blind 17/23, key_step_missing 11/28 |
| Dev and val reproducible | Met | Deterministic generator, committed manifests, `kxeval verify`; post-freeze dev re-run identical (300/300) |
| Fresh held-out set frozen before final evaluation | Met | kxeval-4 test manifest committed (`34b37cc`) before any v1 detector change; run once (`3201b7b`); now consumed |
| All results include raw counts and limitations | Met | [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) |

No minimum recall or FPR was set in advance, so none is claimed as passed. Results on the held-out test: recall 0.787 (240/305), FPR 0.054 (53/973), all synthetic. The weakness judged most serious for real use is ci_artifact_relay (expected build-to-test hand-offs flagged 26/29). It is an **acceptable documented limitation** for a candidate whose output is reviewed by a person and never acts on its own. Declared pipelines are **deferred to v1.1**.

## Gate C: Security. Met

| Criterion | Status | Evidence |
|---|---|---|
| Secure mode is the default | Met | `KX_MODE=secure`; startup refuses without a JWT secret |
| Authentication and authorisation tested | Met | Role tests per endpoint, login throttling, timing |
| Telemetry integrity tested | Met | Signatures, replay, age, sequence, keyed-source forgery |
| Input validation tested | Met | Schema limits, nesting, body size |
| Secrets protected | Met | Env only; never returned; CI secret scans on the diff and the bundle |
| Deployment is least-privilege | Met | Container uid 10001, CapEff 0, read-only root, no socket (checked in CI and Compose); hostwatch runs unprivileged on Linux |
| Audit logging works | Met | Hash chain and append-only triggers; verified by backup |
| Containment requires human approval | Met | Two-person rule, restated workload id, TTL; adapter `none` by default |
| No unresolved critical security issue | Met | No token revocation (Medium): **Acceptable documented limitation**, **deferred to v1.1** |

## Gate D: Collector. Met, with documented limitations

| Criterion | Status | Classification and reasoning |
|---|---|---|
| Windows collection is validated | Met. Windows 11 workstation, non-elevated token (Medium integrity): 18 of 18 checks passed in run 2, covering startup, process, network and file telemetry, signed delivery, a 36 s outage with 0 events lost, health, Ctrl-Break shutdown with flush, resource use and counted permission refusals. Run 1 found that the runtime install lacked psutil and that Ctrl-Break lost buffered events; both were fixed in `b727cfa`. [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md) | **Acceptable documented limitation:** the account is a UAC-filtered administrator account, not a separate standard-user account; one workstation; no Windows service wrapper or soak run. A standard-account run is **deferred to v1.1** |
| Native Linux validated or excluded | Met, narrowly. Validated natively in one environment (development sandbox VM, unprivileged user); not on a standard distribution or under systemd | **Acceptable documented limitation**; distribution runs **deferred to v1.1** |
| Collector reconnect works | Met | Linux: 14 s outage, 5 failed posts, 0 events missing. Windows: 36 s outage window, 4 failed posts, 0 events missing |
| Telemetry loss is visible | Met | Sequence gaps, silent collectors, `dropped_unsent` counter |
| Health reporting works | Met | Heartbeats with capabilities and counters on the Agent Fleet page |
| Permission limitations documented | Met | [COLLECTOR.md](COLLECTOR.md). Refused inspections are now counted in the heartbeat (`counters.denied`) instead of skipped silently; verified on Windows (16 refusals counted against a protected process) |

macOS is **unsupported** in v1 (documented).

## Gate E: Product. Met

| Criterion | Status | Evidence |
|---|---|---|
| All major dashboard areas work | Met | Command Centre, Fleet, Events, Graph, Investigation, Reports, Configuration checked in a browser against a live server |
| No fake live data | Met | Every figure comes from the API; demo data labelled and stored apart (409 on mixing); banner when simulated events are present |
| No dead controls | Met | Controls checked by an independent review pass; missing values shown as "—" with an explanation |
| Incident investigation usable | Met | Lifecycle, history, timeline filters, completeness, ten-section explanation, evidence labels |
| Graph and timeline consistent | Met | Same reconstruction; order-uncertain marks on both |
| Reports can be generated | Met | `GET /api/incidents/{id}/report` and the Reports page |
| Errors and empty states handled | Met | Empty states, 401/403/409/503 messages, live reconnect |

No automated frontend tests: **Deferred to v1.1**.

## Gate F: Release. Met

| Criterion | Status | Evidence |
|---|---|---|
| CI passes | Met | Run 50400581923 at `cca1b82`: every job passed; the docs commit is checked by the same workflow |
| All automated tests pass | Met | 158 backend (+1 Windows-only), 28 benchmark; tsc, lint and build |
| Clean installation works | Met | CI installs from scratch on Linux, Windows and macOS, checks that the runtime requirements alone start the server and the collector, and builds the image. The Windows workstation run used the runtime install only |
| Deployment instructions work | Met | Docker job in CI; Compose run with the v1 image (healthy, hardened, sign-in, restart); see [DEPLOYMENT.md](DEPLOYMENT.md) |
| Backup and restore tested | Met | `test_incident_ids_survive_retention_restart_backup_and_restore`, `test_tampered_backup_is_refused` |
| Documentation matches implementation | Met | docs/v1 checked against the code; OpenAPI drift check in CI |
| Known limitations published | Met | [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) |
| Release notes complete | Met | [RELEASE_NOTES.md](RELEASE_NOTES.md) |

## Before tagging v1.0

1. Merge PR #2, then the v1 PR, after review.
2. The owner's explicit approval to tag.
3. Set `__version__` to `1.0.0`, regenerate `docs/v1/openapi.json`, and tag.
