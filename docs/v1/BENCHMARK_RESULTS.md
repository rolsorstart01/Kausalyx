# Benchmark results for v1 (kxeval-4)

**All telemetry is synthetic.** These numbers describe how the detector behaves on one author's generator. They are not a measure of real-world detection. Protocol: [BENCHMARK_PROTOCOL.md](BENCHMARK_PROTOCOL.md). Raw files: `benchmark/results/kxeval4-*` (predictions, metrics and a report per run); every held-out run is in `benchmark/results/kxeval-ledger.jsonl`.

## 1. What each split is

| Split | Runs | Status | How it was used |
|---|---|---|---|
| dev | 300 | development | Debugging and per-run triage throughout v1. |
| val | 300 | development | Aggregate metrics only, to accept or reject each change. |
| test | 600 | **held out, now consumed** | Generated and frozen (manifest committed in `34b37cc`) before any v1 detector change. Run **once**, after the freeze, with `--final`. It must not be used as a held-out set again. |

Dev and val results are development results. Only the test row is a held-out result.

## 2. Headline

Unit level: a positive unit is one coordinated chain; a negative unit is one benign or single-agent instance. 95 % Wilson intervals in brackets.

| Detector | Split | Recall | FPR | Precision | F1 |
|---|---|---|---|---|---|
| PR #2 head (`e27c264`, hash `a3892b4c`) | dev | 0.832 (129/155) [0.766–0.883] | 0.089 (45/503) [0.068–0.118] | 0.741 | 0.784 |
| PR #2 head | val | 0.809 (123/152) [0.739–0.864] | 0.078 (40/515) [0.058–0.104] | 0.755 | 0.781 |
| **v1 freeze (`3ba232f`, hash `693f5d3a`)** | dev | 0.852 (132/155) [0.787–0.899] | 0.046 (23/503) [0.031–0.068] | 0.852 | 0.852 |
| **v1 freeze** | val | 0.816 (124/152) [0.747–0.869] | 0.031 (16/515) [0.019–0.050] | 0.886 | 0.849 |
| **v1 freeze** | **test (held out, run once)** | **0.787 (240/305)** [0.738–0.829] | **0.054 (53/973)** [0.042–0.071] | 0.819 | 0.803 |

- The PR #2 detector was not run on kxeval-4 test: the protocol allows one held-out run for the release detector, so there is no held-out comparison between the two.
- Strict match (the incident covers at least 2 of the chain's agents), test: recall 0.777 (237/305).
- Run level (v2-compatible), test: recall 0.811 (214/264), FPR 0.119 (40/336).
- Single-event baseline ("any HIGH event"), test: recall 0.344 (105/305), FPR 0.689 (670/973).

## 3. What changed on dev and val, step by step

Each row is a committed detector; the result files carry the hash.

| Step | Commit | Hash | Dev recall | Dev FPR | Val recall | Val FPR |
|---|---|---|---|---|---|---|
| PR #2 head | `e27c264` | `a3892b4c` | 0.832 (129) | 0.089 (45) | 0.809 (123) | 0.078 (40) |
| Correctness: forward-only edges, restart and duplicate fixes | `1191a8e` | `ec665086` | 0.832 (129) | 0.087 (44) | 0.816 (124) | 0.080 (41) |
| DNS correlation, late-answer reconciliation, endpoint baseline | `cb3b285` | `0d1a1161` | 0.852 (132) | 0.089 (45) | 0.822 (125) | 0.080 (41) |
| Grouped co-access evidence, solo-progression rule | `5815c30` | `5b359a18` | 0.852 (132) | 0.062 (31) | 0.822 (125) | 0.047 (24) |
| Unlisted tool is a boundary note, not an impact | `12aa059` | `be60308f` | 0.852 (132) | 0.046 (23) | 0.816 (124) | 0.031 (16) |
| Freeze (no scoring change since the row above) | `3ba232f` | `693f5d3a` | 0.852 (132) | 0.046 (23) | 0.816 (124) | 0.031 (16) |

Denominators: dev 155 positives / 503 negatives, val 152 / 515.

Family changes, PR #2 head to freeze:

| Family | Dev | Val |
|---|---|---|
| audit_sweep (benign) flagged | 12/19 → 0/19 | 10/17 → 0/17 |
| shared_dataset (benign) flagged | 10/16 → 2/16 | 9/23 → 1/23 |
| solo_exfil (single agent) flagged | 4/18 → 1/18 | 8/29 → 1/29 |
| status_probe_burst (benign) flagged | 1/25 → 2/25 | unchanged |
| solo_privesc (single agent) flagged | unchanged | 0/21 → 1/21 |
| dns_staging detected | 12/20 → 15/20 | 7/13 → 8/13 |
| beacon_then_relay detected | unchanged | 12/16 → 13/16 |
| staged_exfil detected | unchanged | 16/18 → 15/18 (one lossy run lost to the boundary-note change) |

## 4. Held-out test in detail

Full report: `benchmark/results/kxeval4-test-current-693f5d3afbde9b32.md`.

**Coordinated families (recall):** fanout_exec 29/30, script_drop_exec 29/30, lineage_pivot 23/24, staged_exfil 18/19, long_relay 20/22 (held out), credential_handoff 18/20, partial_chain 30/35, audit_identity_abuse 14/17, maintenance_relay_abuse 14/17 (held out), beacon_then_relay 20/25, dns_staging 14/18, **dns_tunnel_relay 8/22** (held out), **dns_shared_infra_relay 3/26**.

**Benign and single-agent families (flagged):** background 0/600, cdn_reuse 0/23, scheduled_audit 0/13, audit_sweep 1/31, key_rotation 1/26, solo_privesc 2/63, status_probe_burst 1/14, config_rollout 2/25, ir_sweep 2/25 (held out), shared_dataset 3/24, bulk_sync 3/23, solo_exfil 6/46, deploy_identity 2/15, backup_handoff 4/16, **ci_artifact_relay 26/29** (held out).

**Conditions (recall):** clean 24/27, late_heavy 15/16, host_lag 25/28, duplicates 33/37, dns_late 23/26, out_of_order 25/29, clock_skew_heavy 27/35, collector_outage 23/30, dns_blind 17/23, lossy 17/26, **key_step_missing 11/28**. Recall when the chain's minimum defining evidence was delivered: 0.864 (234/271); when it was not: 0.176 (6/34).

**Latency (detected chains):** median 227 s, p95 2883 s from the first malicious event. Most of it is the chain's own pace (chain wait median 182 s); once the defining evidence has arrived, the excess is 0 s median and 16 s p95.

**Reconstruction (detected chains, medians):** event recall 1.000, event precision 1.000, agent recall 1.000, first event found in 0.850 of chains.

## 5. Misses and false positives, read plainly

- **ci_artifact_relay (benign, test-only): 26 of 29 flagged.** A build agent hands an artefact to a test agent that runs it. On the wire this is the same shape as script_drop_exec (drop, hand-off, execute). Kausalyx has no notion of an expected pipeline between two agents, so it raises them. This is the largest single source of false positives on test (26 of 53).
- **dns_shared_infra_relay: 3 of 26 detected** (dev 4/14, val 7/18, unchanged from PR #2). The drop site sits on a shared content-delivery address, so the address match is weak by design and the DNS link is down-weighted. The benchmark built this family to punish over-broad DNS fixes; v1 does not solve it.
- **dns_tunnel_relay (test-only): 8 of 22.** Exfiltration happens through DNS queries alone; there is no connection to link the hand-off to, and the per-query evidence is weak.
- **key_step_missing: 11 of 28.** When the step that links two agents is never delivered, the chain usually cannot be rebuilt. The completeness rating in the investigation view says so instead of guessing.
- **Single-agent progressions (solo_exfil 6/46).** The solo rule stops most of them, but a single agent touching a shared resource another agent later reads can still form a chain.
- **backup_handoff and bulk_sync.** On dev, 13 of 14 such false positives have a receiving agent that is not the archiver, because the generator falls back to a random agent when a fleet has no archiver. These are labelled benign and the labels were not changed; this is recorded as a benchmark limitation, not a detector fix.

Per protocol, nothing found on test was fixed in v1. These items are the start of the v1.1 list in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## 6. Processing cost

On this machine (4 vCPU cloud VM), test split: 765,479 delivered events in 91.7 s of engine time, 120 µs per event (normalise 36, score 39, relate 28, rescore 8, merge 3 µs); per-event p50 0.1 ms, worst single event 121 ms. End-to-end server latencies are in [PERFORMANCE.md](PERFORMANCE.md).

## 7. After the freeze

Commits after the test run (`698fb59` demo/live separation, `cca1b82` hostwatch SIGTERM flush, and review fixes to demo/live locking and demo resets) changed Python files, so the shipped detector hash is `9b2d9b5659ebca48`, not `693f5d3afbde9b32`. Neither touches detection logic. Dev was re-run at `9b2d9b5659ebca48`: all 300 runs gave predictions identical to the frozen run (timing excluded), recall 0.852 (132/155), FPR 0.046 (23/503). Val and test were not re-run; the test figures above belong to `693f5d3afbde9b32`, and they carry over to the shipped code only through that identity check on dev.

## 8. Reproduce

```bash
cd benchmark
python -m kxeval generate all        # materialise kxeval-4 (deterministic)
python -m kxeval verify all          # compare with the committed manifests
python -m kxeval bench dev           # or val
# the held-out run, already done for 693f5d3a; a second run is refused without --rerun-reason:
python -m kxeval bench test --final --note "..."
```
