# kxeval results: split `test`, detector `frozen` (aa703148c4c8516d)

Dataset kxeval-3 · generator 3.0.0 · scenario set 81771e247dfda910 · split digest `38efb8721398c159` · runs scored: 400

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (216) | TP 130 | FN 86 |
| negative units (672) | FP 92 | TN 580 |

recall 0.602 (95% CI 0.535–0.665) · precision 0.586 · F1 0.594 · FPR 0.137 (95% CI 0.113–0.165) · FDR 0.414

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (216) | TP 127 | FN 89 |
| negative units (672) | FP 92 | TN 580 |

recall 0.588 (95% CI 0.521–0.651) · precision 0.580 · F1 0.584 · FPR 0.137 (95% CI 0.113–0.165) · FDR 0.420

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (216) | TP 65 | FN 151 |
| negative units (672) | FP 422 | TN 250 |

recall 0.301 (95% CI 0.244–0.365) · precision 0.134 · F1 0.185 · FPR 0.628 (95% CI 0.591–0.664) · FDR 0.867

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 400 · TP 111 FN 71 FP 66 TN 152 · recall 0.610 · precision 0.627 · F1 0.618 · FPR 0.303

**Predicted incidents**: 219 total; 126 attributed to a coordinated instance, 93 to a benign/single instance, 0 to background only; incident precision 0.575. True incidents that also absorbed benign/single events: 13.

**Observability**: 190 of 216 positive units had their minimum defining evidence delivered (share 0.880). Recall on observable units 0.653 (124/190); on unobservable units 0.231 (6/26).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 151.2 / 868.3 / 1714.8 (n=130) |
| chain wait (trigger event − first event, true time) | 116.3 / 717.2 / 1578.0 (n=113) |
| delivery delay of the trigger event | 1.5 / 220.4 / 645.6 (n=113) |
| excess over minimum defining evidence | 0.0 / 25.8 / 154.6 (n=124) |

Trigger event belongs to the instance in 0.869 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 23.6 / 212.9 / 366.2 (n=48) |
| normal | 208.5 / 558.2 / 726.2 (n=61) |
| slow | 867.9 / 2223.6 / 2665.3 (n=17) |
| very_slow | 1943.8 / 2639.0 / 2639.0 (n=4) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 142.0 / 636.8 / 719.2 (n=32) |
| delayed | 306.8 / 1497.6 / 1943.8 (n=41) |
| missing | 85.8 / 558.2 / 1714.8 (n=57) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 0.750, agent recall 1.000, first event found 0.877.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| beacon_then_relay | 0.444 | 8 / 18 | 0.246–0.663 | 502.9 / 2223.6 / 2223.6 (n=8) |
| credential_handoff | 0.500 | 8 / 16 | 0.280–0.720 | 120.4 / 734.2 / 734.2 (n=8) |
| dns_staging | 0.455 | 10 / 22 | 0.269–0.653 | 210.2 / 726.2 / 2639.0 (n=10) |
| dns_tunnel_relay | 0.440 | 11 / 25 | 0.267–0.629 | 267.0 / 366.2 / 636.8 (n=11) |
| fanout_exec | 1.000 | 18 / 18 | 0.824–1.000 | 102.8 / 1358.4 / 1943.8 (n=18) |
| lineage_pivot | 0.870 | 20 / 23 | 0.679–0.955 | 35.5 / 130.3 / 146.8 (n=20) |
| long_relay | 0.739 | 17 / 23 | 0.535–0.875 | 306.8 / 1893.5 / 2665.3 (n=17) |
| partial_chain | 0.136 | 3 / 22 | 0.048–0.333 | 183.4 / 251.7 / 251.7 (n=3) |
| script_drop_exec | 0.731 | 19 / 26 | 0.539–0.863 | 140.5 / 1122.3 / 2272.5 (n=19) |
| staged_exfil | 0.696 | 16 / 23 | 0.491–0.844 | 435.2 / 1351.7 / 1497.6 (n=16) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.818 | 18 / 22 | 0.615–0.927 |
| background | 0.000 | 0 / 400 | 0.000–0.009 |
| backup_handoff | 0.229 | 8 / 35 | 0.121–0.390 |
| ci_artifact_relay | 0.722 | 13 / 18 | 0.491–0.875 |
| config_rollout | 0.667 | 14 / 21 | 0.454–0.828 |
| deploy_identity | 0.875 | 21 / 24 | 0.690–0.957 |
| ir_sweep | 0.588 | 10 / 17 | 0.360–0.784 |
| key_rotation | 0.048 | 1 / 21 | 0.009–0.227 |
| shared_dataset | 0.261 | 6 / 23 | 0.126–0.465 |
| solo_exfil | 0.000 | 0 / 33 | 0.000–0.104 |
| solo_privesc | 0.000 | 0 / 37 | 0.000–0.094 |
| status_probe_burst | 0.048 | 1 / 21 | 0.009–0.227 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.696 | 32 / 46 | 0.552–0.809 | 142.0 / 636.8 / 719.2 (n=32) |
| delayed | 0.651 | 41 / 63 | 0.527–0.757 | 306.8 / 1497.6 / 1943.8 (n=41) |
| missing | 0.533 | 57 / 107 | 0.439–0.625 | 85.8 / 558.2 / 1714.8 (n=57) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.152 | 24 / 158 | 0.104–0.216 |
| delayed | 0.125 | 27 / 216 | 0.087–0.176 |
| missing | 0.138 | 41 / 298 | 0.103–0.181 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.826 | 19 / 23 | 0.629–0.930 | 54.5 / 636.8 / 719.2 (n=19) |
| collector_outage | 0.375 | 9 / 24 | 0.212–0.573 | 75.8 / 1351.7 / 1351.7 (n=9) |
| dns_blind | 0.700 | 21 / 30 | 0.521–0.833 | 85.8 / 289.9 / 376.3 (n=21) |
| duplicates | 0.565 | 13 / 23 | 0.368–0.744 | 251.7 / 693.2 / 1161.9 (n=13) |
| host_lag | 0.706 | 12 / 17 | 0.469–0.867 | 208.2 / 473.7 / 868.3 (n=12) |
| key_step_missing | 0.591 | 13 / 22 | 0.387–0.767 | 208.5 / 867.9 / 2272.5 (n=13) |
| late_heavy | 0.652 | 15 / 23 | 0.449–0.812 | 803.3 / 1943.8 / 2223.6 (n=15) |
| lossy | 0.452 | 14 / 31 | 0.292–0.622 | 35.5 / 1714.8 / 2665.3 (n=14) |
| out_of_order | 0.609 | 14 / 23 | 0.408–0.778 | 199.2 / 624.5 / 2639.0 (n=14) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.175 | 14 / 80 | 0.107–0.273 |
| collector_outage | 0.120 | 9 / 75 | 0.064–0.213 |
| dns_blind | 0.167 | 12 / 72 | 0.098–0.269 |
| duplicates | 0.128 | 10 / 78 | 0.071–0.220 |
| host_lag | 0.095 | 6 / 63 | 0.044–0.193 |
| key_step_missing | 0.165 | 13 / 79 | 0.099–0.262 |
| late_heavy | 0.145 | 11 / 76 | 0.083–0.241 |
| lossy | 0.097 | 7 / 72 | 0.048–0.187 |
| out_of_order | 0.130 | 10 / 77 | 0.072–0.223 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.800 | 48 / 60 | 0.682–0.882 | 23.6 / 212.9 / 366.2 (n=48) |
| normal | 0.663 | 61 / 92 | 0.562–0.751 | 208.5 / 558.2 / 726.2 (n=61) |
| slow | 0.386 | 17 / 44 | 0.257–0.534 | 867.9 / 2223.6 / 2665.3 (n=17) |
| very_slow | 0.200 | 4 / 20 | 0.081–0.416 | 1943.8 / 2639.0 / 2639.0 (n=4) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.516 | 80 / 155 | 0.438–0.594 | 142.0 / 726.2 / 1161.9 (n=80) |
| 3 | 0.870 | 20 / 23 | 0.679–0.955 | 188.8 / 1351.7 / 1358.4 (n=20) |
| 4 | 0.727 | 16 / 22 | 0.518–0.869 | 250.2 / 868.3 / 2665.3 (n=16) |
| 5 | 0.875 | 14 / 16 | 0.640–0.965 | 159.5 / 1893.5 / 1943.8 (n=14) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.547 | 52 / 95 | 0.447–0.644 | 159.5 / 1161.9 / 2223.6 (n=52) |
| True | 0.645 | 78 / 121 | 0.556–0.724 | 146.8 / 867.9 / 1497.6 (n=78) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.114 | 45 / 396 | 0.086–0.149 |
| True | 0.170 | 47 / 276 | 0.131–0.219 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

493203 delivered events in 49.053 s: 99.46 µs per event; per-event p50 0.1 ms; worst single event 210.7564 ms.

| stage | µs per event |
|---|---:|

## Definitions

```
Scorer for kxeval: ground truth + predictions -> metrics. Never imports the detector or the runner.

Whether something should have been detected comes only from the scenario labels in the truth files
(coordinated / single / benign). The detector's own classifications, scores and chain labels are
not used to decide correctness.

UNITS (the denominators)
  positive unit   one injected *coordinated* instance (malicious, two or more agents).
  negative unit   one injected *benign* instance, one injected *single-agent* instance, or the
                  background of one run (every run has exactly one background unit).
A run can hold several instances (unrelated incidents at the same time), so units, not runs,
are the primary denominators. Run-level figures are also reported for comparison with v2.

MATCHING
  A predicted incident *matches* an instance if it contains at least one delivered event of that
  instance. (Strict variant: it also contains events of at least two of the instance's agents.)
  Each predicted incident is attributed to: a coordinated instance if it matches one ("true");
  otherwise a negative instance it matches; otherwise "background".

DEFINITIONS
  TP  positive unit matched by at least one predicted incident
  FN  positive unit with no matching predicted incident
  FP  negative unit with at least one predicted incident attributed to it
      (benign/single instance: an incident matching it and no coordinated instance;
       background: an incident matching no instance at all)
  TN  negative unit with no predicted incident attributed to it
  recall = TP / (TP + FN)          precision = TP / (TP + FP)      F1 = 2TP / (2TP + FP + FN)
  false-positive rate (FPR) = FP / (FP + TN)                       FDR = FP / (TP + FP) = 1 - precision
  incident precision = predicted incidents attributed "true" / all predicted incidents
  latency = raised_at - first_t: delivery-clock time the first matching incident was raised minus
            the true time of the instance's first event (over TP units only)
    chain_wait     = true time of the triggering event - first_t   (waiting for the chain to unfold)
    delivery_delay = raised_at - true time of the triggering event  (telemetry delay of that event)
    excess         = raised_at - min_evidence_deliver_t             (time beyond the minimum defining
                     evidence; negative = raised before it)
  Percentiles are nearest-rank. Intervals are Wilson 95 %.
```
