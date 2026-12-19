# Kausalyx benchmark protocol

Written 2026-12-17, before any held-out run. Changes to this file after the first held-out run are listed at the bottom with a date and reason.

## Question

Does Kausalyx raise an incident for a coordinated multi-agent attack chain, and stay quiet otherwise, on telemetry it was not developed against?

## Independence

- `kxbench/generator.py` uses only the Python standard library and never imports `kausalyx` (`tests/test_independence.py` checks this). It shares only the public wire format and the public sandbox-policy format with the detector.
- Every run builds a new fleet: random agent names, roles, hosts, directory layout, internal and external endpoints, and credentials. None of the names, paths or attack scripts in `backend/kausalyx/simulator.py` are reused.
- The detector gets no labels. Per run it trains its behavioural baseline on 2 hours of that fleet's attack-free warm-up traffic (what a deployment does with its own fleet). It keeps the shipped engine configuration and the shipped anomaly threshold. Sandbox policies are derived from warm-up traffic, the way an operator would write allow-lists.
- Ground truth is produced next to the stream and is only read by `kxbench/harness.py` after the run.

## Splits

| Split | Seeds | Families |
|---|---|---|
| dev | 1–60 | dev families only (file_relay, credential_relay, permission_relay, lone_exfil, key_rotation, config_rollout, none) |
| held-out | 100000–100299 | all dev families plus held-out-only families (process_spawn, dns_rendezvous, slow_relay, four_agent_chain, fan_out, lone_privesc, endpoint_burst, audit_sweep, new_agent_onboarding) |

The dev split may be run as often as needed and detector bugs it exposes may be fixed. The held-out split is run once on a frozen detector. The detector's source hash is stored with every result file, and every run is appended to `results/ledger.jsonl`. Any later held-out run is reported as a re-run, next to the first one, never in place of it.

## Conditions

Each run gets one delivery condition: clean; lossy (10 % of events dropped, with collector sequence gaps); out_of_order (25 % of events delayed 5–300 s); or both. Every condition except clean also has per-host clock skew of up to ±20 s and about 1 % duplicates.

## Labels

- Positive run: a coordinated family (two or more agents form one chain).
- Negative run: normal, benign look-alike, or a single agent misbehaving alone. A single-agent attack is a negative for this question, because Kausalyx claims cross-agent reconstruction. Its incidents are still reported separately.

## Metrics (primary first)

1. Run-level recall: the share of positive runs where at least one incident contains at least one attack event.
2. Run-level FPR: the share of negative runs with any incident. Precision is TP / (TP + FP) at run level.
3. Detection latency: the delivery time at which the matching incident is first raised, minus the true time of the first attack event.
4. Reconstruction quality for detected runs: event recall and precision, agent recall, edge precision, and whether the true first event is included.
5. The same metrics broken down by family, kind and condition.
6. Comparison: a single-event detector that alerts on any event Kausalyx scores HIGH or above (same anomaly model and policies, no correlation).

No threshold, weight or rule is tuned on held-out results.

## Held-out run record

| Date | Detector hash | Note | Recall | FPR |
|---|---|---|---|---|
| 2026-12-17 | 5dd7325c06ba88e3 | first held-out run | 0.775 (79/102) | 0.116 (23/198) |

## Changes after the first held-out run

- 2026-12-17: added `kxbench/misses.py` and `kxbench/analyst_eval.py`. Both are analysis tools only. No detector code, threshold, generator or seed was changed.
- 2026-12-17: API, collector, analyst and schema files changed (detector hash now `73b907c704606fd8`). A dev re-run gave results identical to `5dd7325c` on all 60 runs, record by record, so the held-out result still describes current detection.

## Protocol v2 (written 2026-12-18, before any final2 run)

The original held-out split cannot evaluate an improved detector: its families and generator code were read while improving the detector, and its results were used to choose what to work on. v2 adds fresh splits instead of re-using it.

| Split | Seeds | Families | Use |
|---|---|---|---|
| dev2 | 200000–200119 | dev + held-out + v2 families (partial_relay, beacon_first_relay, canary_rollout, deploy_rollout) | development; run as often as needed |
| final2 | 300000–300399 | all of the above + final-only families (very_slow_relay, credential_partial, tooling_push, dataset_refresh) | run once per detector, after freezing |

- Conditions in dev2/final2 add `late_heavy` (40 % of events delayed up to 900 s) and `collector_outage` (one collector goes dark for a stretch, then resumes) to the four v1 conditions.
- final2 seeds and the four final-only families were not generated, run or inspected while the detector was being changed. The final-only family code was written alongside the dev2 families, by the same author as the detector, before the detector work started. That is a real limitation: the author knows what kinds of scenario exist, though not how any final2 run looks.
- Labels and metrics are as in v1. Added: F1, latency p90/p95, Wilson 95 % intervals, per-condition and per-family tables, and three latency clocks (delivery time of the incident; event time of the trigger; event time of the first cross-agent link).
- Freeze rule: the detector is frozen at the commit that adds this section plus any later commit that touches only docs or benchmark tooling. final2 is run once with that detector and once with the frozen original (`KX_BENCH_DETECTOR=frozen`). Both results are reported as they come out. No detector change is made after seeing final2; if a bug is found it is reported, not fixed, in this evaluation.
