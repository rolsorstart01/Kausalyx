# Post-validation engineering report (2026-12-18)

Branch `claude/project-thread-0h7t5j`. The original detector is preserved at `benchmark/frozen/kausalyx` (tag `baseline-detector-73b907c7`) and the original report at [benchmark-report.md](benchmark-report.md); neither was changed. The improved detector was frozen at tag `detector-freeze-v2` (hash `450a722d`) before the final run.

**Same author caveat.** The benchmark generator, its new families and the detector were all written by the same author. The generator never imports the detector, and the final split's seeds and four final-only families were never run or inspected during development, but shared blind spots are likely. All telemetry is synthetic.

## 1. Original problems

| Problem (from the first validation) | Evidence |
|---|---|
| 22.5 % of coordinated chains missed; slow chains worst (slow_relay recall 0.30) | held-out record `5dd7325c` |
| Config rollouts caused 73 % of false positives | same |
| Chains with fewer than 3 stages never raised | same |
| Late events outside the window broke links | dev triage of missed runs |
| Median detection 207 s after the first attack event | same |
| Signatures off by default; unsigned events correlated; no login throttle | threat model 2026-12-17 |
| llama3.2 failed grounding on 8 of 12 incidents | analyst evaluation v1 |

## 2. Code changes

| Commit | Change |
|---|---|
| `4b3ccc9` | Freeze the original detector and report; fix a flaky dedup test |
| `f8528eb` | Generator 2.0: dev2/final2 splits, new families (partial chains, staged rollouts, shared deploy identity) and conditions (very late events, collector outage). Harness adds F1, p90/p95, Wilson CIs, per-family/condition tables, a run ledger, and refuses triage on final data |
| `72954f5` | Engine: reorder-tolerant scoring (a late event re-scores its cluster instead of being dropped), credentials seen in baseline are not evidence, SUSPECTED needs an impact indicator, long-lived identity links instead of wider time windows |
| `44e27a8` | Incomplete chains: a hand-off followed by downstream impact is raised with fewer than 3 stages. Every cluster carries a label: `confirmed_observed`, `partially_observed`, `inferred`, `unverified_hypothesis`, plus the list of unobserved stages. Credential owners replace fleet counts, so a staged rollout by the credential's owner is context, not evidence. No global config whitelist |
| `df243b7` | Normaliser reconciles late events against reported sequence gaps (gap → late_fill) and exposes filled/still-missing counts |
| `b99c383` | `KX_MODE=secure` by default (signatures required, real JWT secret required); `KX_MODE=dev` is an explicit, logged, less secure mode. Login throttle (5/min per address, 10/min per account), metadata nesting limit |
| `409e5c8` | User creation no longer echoes database errors |
| `132154c` | Collector: partial file-read visibility (open handles at poll time); events dropped before sending are counted and reported |
| `3de55ec` | Analyst: facts vs hypotheses with confidence; rejects invented IPs/paths, action claims and dismissals; telemetry cannot close its delimiter |
| `5eab776` | API (additive): incidents and reconstructions carry `chain_status`, `unobserved`, `impact_indicators`, `engine_notes` |
| `d443cac` | UI: chain assessment panel on the Incident Graph (how much was observed, why it is suspicious with evidence links, what is missing, safe next steps); per-link uncertainty in the edge inspector |
| `f9a647f` | Security: in secure mode, an event from a keyed source with a missing or wrong signature is rejected (kept in `raw_ingest`). Found by the Docker check |
| `68e2227` | Benchmark protocol v2 and freeze, written before the final run |

No API field was removed or renamed. No new dependencies.

## 3. Tests

`cd backend; python -m pytest -q tests` → **65 passed** (api, analyst, core, correlation, hostwatch). New tests cover: late-event reconciliation, partial chains, credential owners, secure/dev modes, login throttle, nesting limit, forged signatures on keyed sources, dropped-event counters, analyst grounding and injection checks, chain status in reconstructions. Frontend: `tsc --noEmit` clean, `npm run build` passes.

## 4. New benchmark on fresh data (final2)

400 runs, seeds 300000–300399, generator 2.0.0, run once per detector after freezing. Raw files: `benchmark/results/final2-450a722d1b73c0b3.json` (improved), `final2-aa703148c4c8516d.json` (frozen original); both rows are in `ledger.jsonl`.

Definitions: a positive run is a coordinated family (two or more agents in one chain). TP = positive run with an incident containing an attack event; FP = negative run (normal, benign look-alike or single-agent misbehaviour) with any incident. Latency = delivery time the matching incident was raised minus the true time of the first attack event, over detected runs.

| | Improved | Frozen original | Single-event baseline |
|---|---|---|---|
| Confusion (TP/FN/FP/TN) | 118 / 27 / 23 / 232 | 86 / 59 / 59 / 196 | 24 / 121 / 185 / 70 |
| Recall (95 % CI) | **0.814** (0.743–0.869) | 0.593 (0.512–0.670) | 0.166 |
| False-positive rate (95 % CI) | **0.090** (0.061–0.132) | 0.231 (0.184–0.287) | 0.725 |
| Precision | 0.837 | 0.593 | 0.115 |
| F1 | 0.825 | 0.593 | 0.136 |
| Latency median / p90 / p95 (s) | 270.6 / 1245 / 2284 | 221.6 / 696 / 841 | — |
| First attack event in reconstruction | 59 % | 44 % | — |

**By delivery condition** (recall; FPR):

| Condition | Improved | Frozen |
|---|---|---|
| clean | 0.96 (25/26); 0.17 (7/41) | 0.81; 0.27 |
| out_of_order | 0.92 (22/24); 0.07 | 0.71; 0.24 |
| late_heavy (40 % delayed up to 900 s) | 0.87 (13/15); 0.10 | 0.67; 0.29 |
| collector_outage | 0.82 (18/22); 0.11 | 0.55; 0.15 |
| lossy (10 % dropped) | 0.71 (22/31); 0.05 | 0.45; 0.23 |
| lossy_out_of_order | 0.67 (18/27); 0.05 | 0.44; 0.23 |

**By family**, notable rows (✱ = final-only family, never seen during development):

| Family | Improved | Frozen |
|---|---|---|
| slow_relay | recall 0.86 (12/14) | 0.21 |
| very_slow_relay ✱ | 0.78 (7/9) | 0.00 |
| credential_partial ✱ | 0.81 (13/16) | 0.19 |
| partial_relay | 0.69 (9/13) | 0.38 |
| dns_rendezvous | **0.47 (8/17)** | 0.53 |
| process_spawn | 0.67 (8/12) | 0.67 |
| config_rollout | FPR 0.15 (2/13) | 0.77 |
| canary_rollout / deploy_rollout | 0.11 / 0.14 | 0.89 / 0.93 |
| tooling_push ✱ | 0.15 (2/13) | 0.62 |
| dataset_refresh ✱ | **0.62 (8/13)** | 0.46 |
| audit_sweep | **0.50 (5/10)** | 0.40 |

## Reproduction

All commands from the repository root, Python 3.11, no extra dependencies.

```powershell
cd backend; python -m pytest -q tests                         # 65 tests
cd ..\frontend; npm ci; npm run build                         # UI type-check and build
cd ..\benchmark
python -m kxbench.harness dev2                                 # development split: run as often as needed
$env:KX_BENCH_DETECTOR="frozen"; python -m kxbench.harness dev2; Remove-Item Env:KX_BENCH_DETECTOR
python -m kxbench.analyst_eval dev2 --model llama3.2:latest --limit 12   # needs Ollama
```

Every harness run writes `benchmark/results/<split>-<detector hash>.json` and appends a row to `ledger.jsonl`. The generator is deterministic per seed, and each record stores the SHA-256 of its event stream, so a re-run can be checked byte for byte. final2 must not be re-run for tuning (protocol v2); its two runs are already recorded.

**Latency distribution on final2** (improved detector, 118 detected runs): median 270.6 s, p90 1245 s, **p95 2284 s**. The tail is the slow and very slow relay families (median detection 1197 s and 2430 s): their steps are spaced far apart by design, and the incident is raised when the impact step arrives, so detection time follows chain length. Event-time median 234.9 s; first cross-agent link median 212.9 s. Processing cost is about 0.3 ms per event (p50), so the delay is waiting for evidence, not computation.

## Configuration and migration changes

- **New:** `KX_MODE` (`secure` default, or `dev`). In secure mode `KX_JWT_SECRET` (32+ characters) is required and `KX_REQUIRE_SIGNATURES` defaults to on.
- **Changed default:** `KX_REQUIRE_SIGNATURES` is now unset in `.env.example` (follows the mode) instead of `0`. **Upgrade impact:** a deployment that ingested live events from collectors without keys must either add keys to `KX_COLLECTOR_KEYS` or set `KX_MODE=dev` knowingly. The built-in demo is unaffected (simulated events run inside the server).
- No database schema migration, no new dependencies, no API field removed or renamed (new response fields are additive).

**Clean-deployment check (2026-12-18):** with an empty environment the server refuses to start ("KX_JWT_SECRET is required in secure mode"). With only `KX_JWT_SECRET` set it starts with `mode=secure`, `require_signatures=True`, `/api/health` reports `"mode":"secure"`, it warns that live ingest will be rejected until collector keys are configured, and an unsigned ingest request is refused. Docker Compose refuses to start without `KX_JWT_SECRET` (section 10).

## 5. Comparison with the frozen baseline

On the same fresh data, the improved detector finds 32 more chains and raises 36 fewer false incidents. The gains are concentrated where the work aimed: slow and very slow chains, partial chains, and staged rollouts.

**Where it is worse, stated plainly:**
- **Slower.** Median latency +49 s; p95 2284 s vs 841 s. Part of this is real (the engine waits for an impact indicator before raising SUSPECTED) and part is that it now detects very slow chains the original missed entirely, which take 40 minutes by construction.
- **dns_rendezvous** recall 0.47, slightly below the original's 0.53 (one run; within noise, but not an improvement).
- **dataset_refresh** (new benign family) FPR 0.62 vs 0.46, and **audit_sweep** 0.50 vs 0.40. Bulk read/write by many agents still looks like coordinated collection.
- **Clean-condition FPR is 0.17**, higher than under lossy delivery (0.05): with full telemetry more weak links are visible.

The original held-out numbers (recall 0.775, FPR 0.116) are not comparable with final2: final2 has harder families and conditions, and the frozen original drops from 0.775 to 0.593 recall on it.

## 6. Threat model

Updated in [../threat-model.md](../threat-model.md) (section "Review, 2026-12-18"). Highlights: signatures enforced by default; forged signatures on keyed sources rejected; login throttled; nesting limit; analyst delimiter escape and action/dismissal rejection; no DB errors in responses. WebSocket tokens were already off the URL (first-message auth).

## 7. Limitations

See [../limitations.md](../limitations.md); additions from this round are in section 12 below. The core ones remain: synthetic data from one author; no kernel-level telemetry; SQLite single process; in-memory rate limits.

## 8. Collector capability report (`python -m kausalyx.hostwatch`)

In the requested order. The collector declares this list in every heartbeat, and the Agent Fleet page shows it.

| Capability | Status | Notes |
|---|---|---|
| DNS queries | **Unobservable** | No portable unprivileged source. Packet capture, ETW or eBPF would work but need privileges and are invasive, so they were not added. The in-process audit-hook collector (`kausalyx.lab`) sees lookups made by Python code in its own process only |
| File reads | **Partially observed (new)** | Files an agent process holds open at poll time. Short reads that open and close between polls are missed |
| Process ancestry | Observed | Parent chain up to 4 levels; processes shorter than the 1 s poll can be missed |
| Container lifecycle / config | Observed when the docker CLI can reach a daemon | Covers every container on the host, not only agent containers. Config change: observed for listed files by content hash |
| Health and telemetry loss | Observed (extended) | Heartbeat, per-collector sequence numbers (gaps, late fills, stale), and new `dropped_unsent` counter for events the emitter could not deliver |
| Outbound connections | Observed with a limit | Short TCP connections between polls were not captured in the Docker test (see 10) |

## 9. AI analyst evaluation

[analyst-evaluation-v2.md](analyst-evaluation-v2.md). Short version: with llama3.2 3B no accepted answer repeated the injection or invented evidence, but **0 of 12** clean answers passed the stricter checks (v1: 4 of 12), mostly schema failures. The analyst is safe and currently not useful at this model size; the deterministic summary is what users see. Larger models were not evaluated.

## 10. Docker verification

Docker Desktop 29.10.1, Linux engine, on a Windows 11 host. **Native Linux hosts were not tested.**

| Check | Result |
|---|---|
| Build and health | Both containers healthy; `/api/health` → `{"ok":true,"mode":"secure"}` |
| Privileges | user `kx` (uid 10001), `ReadonlyRootfs=true`, `CapDrop=[ALL]`, `CapAdd=[]`, `no-new-privileges`, no Docker socket; only the `kx-data` volume and tmpfs `/tmp` writable (`touch /etc/x` and `/app/x` fail) |
| Startup without keys | Warns that all live ingest will be rejected |
| Collector → backend | Real `hostwatch` on the Windows host sent signed events; all stored `verified` (38 in the first run, 67 after the rebuild) |
| Ingest without token | 401 |
| Forged event claiming the `hostwatch` source | First run: **accepted** (gap). After `f9a647f`: rejected, "signature missing or invalid for a keyed source" |
| Shutdown / restart | Graceful stop in about 1 s; healthy again in about 4 s; events and audit log persisted |
| Limits seen | Short-lived TCP connections from the probe were not captured (polling) |

## 11. README and setup

README documents secure vs dev mode, Docker, the host collector, tests and the benchmark commands. `.env.example` shows the secure and dev settings. Headline results updated to the final2 run.

## 12. Remaining problems, by severity

1. **High: results are only on synthetic data from the same author.** No real-world validation. Next step: replay real agent telemetry or have someone else write scenarios.
2. **High: no DNS or kernel-level visibility.** DNS-based coordination (dns_rendezvous recall 0.47) is the weakest attack family. Fix needs an ETW/eBPF collector with an explicit privilege decision.
3. **High: a compromised collector with a valid key can still lie.** No second-source cross-check.
4. **Medium: bulk benign activity** (audit sweeps, dataset refresh) is flagged in about half of runs.
5. **Medium: detection is slow** (median 271 s, p95 38 min) because the engine waits for impact. It reconstructs; it does not stop chains early.
6. **Medium: lossy telemetry** drops recall to 0.67–0.71.
7. **Medium: the AI analyst** adds nothing with a 3B model (0/12 accepted).
8. **Low: rate limits and login throttle are in memory**, per process; no token revocation.
9. **Low: audit log hash chain** can be rewritten by someone with database write access.
