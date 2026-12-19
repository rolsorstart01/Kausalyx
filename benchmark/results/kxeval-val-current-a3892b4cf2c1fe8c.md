# kxeval results: split `val`, detector `current` (a3892b4cf2c1fe8c)

Dataset kxeval-3 · generator 3.0.0 · scenario set 81771e247dfda910 · split digest `e54a63650eb58ce9` · runs scored: 200

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (104) | TP 92 | FN 12 |
| negative units (327) | FP 32 | TN 295 |

recall 0.885 (95% CI 0.809–0.933) · precision 0.742 · F1 0.807 · FPR 0.098 (95% CI 0.070–0.135) · FDR 0.258

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (104) | TP 91 | FN 13 |
| negative units (327) | FP 32 | TN 295 |

recall 0.875 (95% CI 0.798–0.925) · precision 0.740 · F1 0.802 · FPR 0.098 (95% CI 0.070–0.135) · FDR 0.260

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (104) | TP 26 | FN 78 |
| negative units (327) | FP 204 | TN 123 |

recall 0.250 (95% CI 0.177–0.341) · precision 0.113 · F1 0.156 · FPR 0.624 (95% CI 0.570–0.675) · FDR 0.887

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 200 · TP 80 FN 10 FP 20 TN 90 · recall 0.889 · precision 0.800 · F1 0.842 · FPR 0.182

**Predicted incidents**: 121 total; 89 attributed to a coordinated instance, 32 to a benign/single instance, 0 to background only; incident precision 0.736. True incidents that also absorbed benign/single events: 5.

**Observability**: 94 of 104 positive units had their minimum defining evidence delivered (share 0.904). Recall on observable units 0.936 (88/94); on unobservable units 0.400 (4/10).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 193.5 / 1282.7 / 2350.9 (n=92) |
| chain wait (trigger event − first event, true time) | 160.9 / 1589.4 / 2349.2 (n=83) |
| delivery delay of the trigger event | 1.4 / 172.6 / 232.4 (n=83) |
| excess over minimum defining evidence | 0.0 / 12.0 / 16.3 (n=88) |

Trigger event belongs to the instance in 0.902 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 35.7 / 149.5 / 221.9 (n=27) |
| normal | 219.6 / 387.5 / 464.3 (n=42) |
| slow | 869.0 / 1208.7 / 1282.7 (n=12) |
| very_slow | 2274.8 / 5165.0 / 5320.6 (n=11) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 247.5 / 5165.0 / 5320.6 (n=18) |
| delayed | 268.5 / 1884.2 / 2350.9 (n=38) |
| missing | 103.3 / 1282.7 / 1755.0 (n=36) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.935.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| beacon_then_relay | 0.889 | 8 / 9 | 0.565–0.980 | 808.6 / 5165.0 / 5165.0 (n=8) |
| credential_handoff | 1.000 | 15 / 15 | 0.796–1.000 | 192.9 / 1154.5 / 1156.2 (n=15) |
| dns_staging | 0.632 | 12 / 19 | 0.410–0.808 | 193.5 / 363.5 / 387.5 (n=12) |
| fanout_exec | 1.000 | 12 / 12 | 0.757–1.000 | 146.1 / 1755.0 / 1884.2 (n=12) |
| lineage_pivot | 0.923 | 12 / 13 | 0.667–0.986 | 49.3 / 60.1 / 149.5 (n=12) |
| partial_chain | 1.000 | 14 / 14 | 0.785–1.000 | 325.9 / 2274.8 / 2350.9 (n=14) |
| script_drop_exec | 0.875 | 7 / 8 | 0.529–0.978 | 247.5 / 1208.7 / 1208.7 (n=7) |
| staged_exfil | 0.857 | 12 / 14 | 0.601–0.960 | 160.8 / 1591.3 / 5320.6 (n=12) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.688 | 11 / 16 | 0.444–0.858 |
| background | 0.000 | 0 / 200 | 0.000–0.019 |
| backup_handoff | 0.182 | 2 / 11 | 0.051–0.477 |
| config_rollout | 0.125 | 1 / 8 | 0.022–0.471 |
| deploy_identity | 0.167 | 1 / 6 | 0.030–0.564 |
| key_rotation | 0.000 | 0 / 13 | 0.000–0.228 |
| shared_dataset | 0.737 | 14 / 19 | 0.512–0.882 |
| solo_exfil | 0.062 | 1 / 16 | 0.011–0.283 |
| solo_privesc | 0.053 | 1 / 19 | 0.009–0.246 |
| status_probe_burst | 0.053 | 1 / 19 | 0.009–0.246 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.947 | 18 / 19 | 0.754–0.991 | 247.5 / 5165.0 / 5320.6 (n=18) |
| delayed | 0.974 | 38 / 39 | 0.868–0.996 | 268.5 / 1884.2 / 2350.9 (n=38) |
| missing | 0.783 | 36 / 46 | 0.644–0.877 | 103.3 / 1282.7 / 1755.0 (n=36) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.130 | 10 / 77 | 0.072–0.223 |
| delayed | 0.088 | 10 / 113 | 0.049–0.155 |
| missing | 0.088 | 12 / 137 | 0.051–0.147 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.917 | 11 / 12 | 0.646–0.985 | 307.1 / 5165.0 / 5320.6 (n=11) |
| collector_outage | 0.750 | 9 / 12 | 0.468–0.911 | 146.1 / 1591.3 / 1591.3 (n=9) |
| dns_blind | 0.889 | 8 / 9 | 0.565–0.980 | 26.9 / 219.6 / 219.6 (n=8) |
| duplicates | 1.000 | 7 / 7 | 0.646–1.000 | 227.4 / 1156.2 / 1156.2 (n=7) |
| host_lag | 1.000 | 12 / 12 | 0.757–1.000 | 192.9 / 387.5 / 416.0 (n=12) |
| key_step_missing | 0.727 | 8 / 11 | 0.434–0.902 | 103.3 / 1755.0 / 1755.0 (n=8) |
| late_heavy | 0.923 | 12 / 13 | 0.667–0.986 | 325.5 / 2274.8 / 2350.9 (n=12) |
| lossy | 0.786 | 11 / 14 | 0.524–0.924 | 161.4 / 1128.3 / 4887.4 (n=11) |
| out_of_order | 1.000 | 14 / 14 | 0.785–1.000 | 268.5 / 1884.2 / 4454.2 (n=14) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.136 | 6 / 44 | 0.064–0.267 |
| collector_outage | 0.098 | 4 / 41 | 0.039–0.226 |
| dns_blind | 0.121 | 4 / 33 | 0.048–0.273 |
| duplicates | 0.121 | 4 / 33 | 0.048–0.273 |
| host_lag | 0.000 | 0 / 28 | 0.000–0.121 |
| key_step_missing | 0.088 | 3 / 34 | 0.030–0.230 |
| late_heavy | 0.163 | 7 / 43 | 0.081–0.300 |
| lossy | 0.035 | 1 / 29 | 0.006–0.172 |
| out_of_order | 0.071 | 3 / 42 | 0.025–0.190 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.871 | 27 / 31 | 0.712–0.949 | 35.7 / 149.5 / 221.9 (n=27) |
| normal | 0.894 | 42 / 47 | 0.774–0.954 | 219.6 / 387.5 / 464.3 (n=42) |
| slow | 0.923 | 12 / 13 | 0.667–0.986 | 869.0 / 1208.7 / 1282.7 (n=12) |
| very_slow | 0.846 | 11 / 13 | 0.578–0.957 | 2274.8 / 5165.0 / 5320.6 (n=11) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.859 | 61 / 71 | 0.760–0.922 | 227.4 / 1282.7 / 2350.9 (n=61) |
| 3 | 0.947 | 18 / 19 | 0.754–0.991 | 186.8 / 1884.2 / 5320.6 (n=18) |
| 4 | 0.923 | 12 / 13 | 0.667–0.986 | 78.8 / 285.6 / 464.3 (n=12) |
| 5 | 1.000 | 1 / 1 | 0.206–1.000 | 24.0 / 24.0 / 24.0 (n=1) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.863 | 44 / 51 | 0.743–0.932 | 285.6 / 2274.8 / 4887.4 (n=44) |
| True | 0.906 | 48 / 53 | 0.797–0.959 | 158.4 / 1154.5 / 1282.7 (n=48) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.042 | 8 / 190 | 0.021–0.081 |
| True | 0.175 | 24 / 137 | 0.121–0.247 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

241051 delivered events in 33.386 s: 138.5 µs per event; per-event p50 0.1 ms; worst single event 283.4778 ms.

| stage | µs per event |
|---|---:|
| incident | 0.35 |
| merge | 4.11 |
| normalise | 43.49 |
| relate | 26.41 |
| rescore | 10.49 |
| score | 45.75 |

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
