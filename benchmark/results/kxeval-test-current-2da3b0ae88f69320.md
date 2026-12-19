# kxeval results: split `test`, detector `current` (2da3b0ae88f69320)

Dataset kxeval-3 · generator 3.0.0 · scenario set 81771e247dfda910 · split digest `38efb8721398c159` · runs scored: 400

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (216) | TP 173 | FN 43 |
| negative units (672) | FP 64 | TN 608 |

recall 0.801 (95% CI 0.743–0.849) · precision 0.730 · F1 0.764 · FPR 0.095 (95% CI 0.075–0.120) · FDR 0.270

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (216) | TP 169 | FN 47 |
| negative units (672) | FP 64 | TN 608 |

recall 0.782 (95% CI 0.723–0.832) · precision 0.725 · F1 0.753 · FPR 0.095 (95% CI 0.075–0.120) · FDR 0.275

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (216) | TP 65 | FN 151 |
| negative units (672) | FP 422 | TN 250 |

recall 0.301 (95% CI 0.244–0.365) · precision 0.134 · F1 0.185 · FPR 0.628 (95% CI 0.591–0.664) · FDR 0.867

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 400 · TP 148 FN 34 FP 45 TN 173 · recall 0.813 · precision 0.767 · F1 0.789 · FPR 0.206

**Predicted incidents**: 230 total; 166 attributed to a coordinated instance, 64 to a benign/single instance, 0 to background only; incident precision 0.722. True incidents that also absorbed benign/single events: 13.

**Observability**: 190 of 216 positive units had their minimum defining evidence delivered (share 0.880). Recall on observable units 0.868 (165/190); on unobservable units 0.308 (8/26).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 212.9 / 1738.7 / 2730.0 (n=173) |
| chain wait (trigger event − first event, true time) | 187.8 / 1738.2 / 2728.8 (n=160) |
| delivery delay of the trigger event | 1.3 / 105.4 / 231.8 (n=160) |
| excess over minimum defining evidence | 0.0 / 12.1 / 16.4 (n=165) |

Trigger event belongs to the instance in 0.925 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 19.9 / 97.7 / 145.9 (n=52) |
| normal | 218.5 / 580.1 / 797.9 (n=73) |
| slow | 1145.9 / 1790.5 / 1876.9 (n=33) |
| very_slow | 3443.2 / 5440.3 / 6918.1 (n=15) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 183.4 / 1161.9 / 5440.3 (n=37) |
| delayed | 348.0 / 1790.5 / 2223.6 (n=55) |
| missing | 177.9 / 1714.8 / 2730.0 (n=81) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.867.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| beacon_then_relay | 0.778 | 14 / 18 | 0.548–0.910 | 1473.7 / 4989.4 / 5440.3 (n=14) |
| credential_handoff | 0.938 | 15 / 16 | 0.717–0.989 | 189.4 / 1145.9 / 1146.7 (n=15) |
| dns_staging | 0.500 | 11 / 22 | 0.307–0.693 | 613.0 / 2022.8 / 2639.0 (n=11) |
| dns_tunnel_relay | 0.400 | 10 / 25 | 0.234–0.593 | 267.0 / 636.8 / 1197.5 (n=10) |
| fanout_exec | 1.000 | 18 / 18 | 0.824–1.000 | 102.8 / 1186.1 / 1891.6 (n=18) |
| lineage_pivot | 0.870 | 20 / 23 | 0.679–0.955 | 35.5 / 125.1 / 145.9 (n=20) |
| long_relay | 1.000 | 23 / 23 | 0.857–1.000 | 348.0 / 1876.9 / 3443.2 (n=23) |
| partial_chain | 0.773 | 17 / 22 | 0.566–0.899 | 191.0 / 1194.0 / 2730.0 (n=17) |
| script_drop_exec | 0.962 | 25 / 26 | 0.811–0.993 | 173.8 / 1196.1 / 1598.3 (n=25) |
| staged_exfil | 0.870 | 20 / 23 | 0.679–0.955 | 435.2 / 1497.6 / 1843.1 (n=20) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.864 | 19 / 22 | 0.667–0.953 |
| background | 0.000 | 0 / 400 | 0.000–0.009 |
| backup_handoff | 0.200 | 7 / 35 | 0.100–0.359 |
| ci_artifact_relay | 0.722 | 13 / 18 | 0.491–0.875 |
| config_rollout | 0.000 | 0 / 21 | 0.000–0.155 |
| deploy_identity | 0.042 | 1 / 24 | 0.007–0.202 |
| ir_sweep | 0.529 | 9 / 17 | 0.310–0.738 |
| key_rotation | 0.000 | 0 / 21 | 0.000–0.155 |
| shared_dataset | 0.565 | 13 / 23 | 0.368–0.744 |
| solo_exfil | 0.000 | 0 / 33 | 0.000–0.104 |
| solo_privesc | 0.000 | 0 / 37 | 0.000–0.094 |
| status_probe_burst | 0.095 | 2 / 21 | 0.026–0.289 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.804 | 37 / 46 | 0.668–0.893 | 183.4 / 1161.9 / 5440.3 (n=37) |
| delayed | 0.873 | 55 / 63 | 0.769–0.934 | 348.0 / 1790.5 / 2223.6 (n=55) |
| missing | 0.757 | 81 / 107 | 0.668–0.828 | 177.9 / 1714.8 / 2730.0 (n=81) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.114 | 18 / 158 | 0.073–0.173 |
| delayed | 0.088 | 19 / 216 | 0.057–0.133 |
| missing | 0.091 | 27 / 298 | 0.063–0.129 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.826 | 19 / 23 | 0.629–0.930 | 54.5 / 655.1 / 719.2 (n=19) |
| collector_outage | 0.708 | 17 / 24 | 0.508–0.851 | 191.0 / 4386.6 / 4989.4 (n=17) |
| dns_blind | 0.867 | 26 / 30 | 0.703–0.947 | 102.8 / 1194.0 / 1196.1 (n=26) |
| duplicates | 0.783 | 18 / 23 | 0.581–0.903 | 255.5 / 5440.3 / 6918.1 (n=18) |
| host_lag | 0.882 | 15 / 17 | 0.657–0.967 | 298.0 / 797.9 / 1473.7 (n=15) |
| key_step_missing | 0.727 | 16 / 22 | 0.518–0.869 | 208.5 / 1033.9 / 2272.5 (n=16) |
| late_heavy | 0.870 | 20 / 23 | 0.679–0.955 | 803.3 / 1891.6 / 2223.6 (n=20) |
| lossy | 0.710 | 22 / 31 | 0.534–0.839 | 177.9 / 2730.0 / 3493.7 (n=22) |
| out_of_order | 0.870 | 20 / 23 | 0.679–0.955 | 214.6 / 985.1 / 2022.8 (n=20) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.125 | 10 / 80 | 0.069–0.215 |
| collector_outage | 0.107 | 8 / 75 | 0.055–0.197 |
| dns_blind | 0.111 | 8 / 72 | 0.057–0.204 |
| duplicates | 0.103 | 8 / 78 | 0.053–0.190 |
| host_lag | 0.032 | 2 / 63 | 0.009–0.109 |
| key_step_missing | 0.076 | 6 / 79 | 0.035–0.156 |
| late_heavy | 0.118 | 9 / 76 | 0.064–0.210 |
| lossy | 0.069 | 5 / 72 | 0.030–0.152 |
| out_of_order | 0.104 | 8 / 77 | 0.054–0.192 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.867 | 52 / 60 | 0.758–0.931 | 19.9 / 97.7 / 145.9 (n=52) |
| normal | 0.793 | 73 / 92 | 0.700–0.864 | 218.5 / 580.1 / 797.9 (n=73) |
| slow | 0.750 | 33 / 44 | 0.606–0.854 | 1145.9 / 1790.5 / 1876.9 (n=33) |
| very_slow | 0.750 | 15 / 20 | 0.531–0.888 | 3443.2 / 5440.3 / 6918.1 (n=15) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.729 | 113 / 155 | 0.654–0.793 | 191.0 / 1598.3 / 2730.0 (n=113) |
| 3 | 0.957 | 22 / 23 | 0.790–0.992 | 188.8 / 1351.7 / 1497.6 (n=22) |
| 4 | 1.000 | 22 / 22 | 0.851–1.000 | 348.0 / 1876.9 / 3493.7 (n=22) |
| 5 | 1.000 | 16 / 16 | 0.806–1.000 | 159.5 / 1891.6 / 3443.2 (n=16) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.810 | 77 / 95 | 0.720–0.877 | 212.9 / 2223.6 / 3493.7 (n=77) |
| True | 0.793 | 96 / 121 | 0.713–0.856 | 210.2 / 1197.5 / 1790.5 (n=96) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.071 | 28 / 396 | 0.049–0.100 |
| True | 0.130 | 36 / 276 | 0.096–0.175 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

493203 delivered events in 65.383 s: 132.57 µs per event; per-event p50 0.1 ms; worst single event 204.4043 ms.

| stage | µs per event |
|---|---:|
| incident | 0.33 |
| merge | 5.09 |
| normalise | 41.89 |
| relate | 25.35 |
| rescore | 8.98 |
| score | 43.9 |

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
