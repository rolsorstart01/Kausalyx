# kxeval results: split `test`, detector `current` (693f5d3afbde9b32)

Dataset kxeval-4 · generator 4.0.0 · scenario set 3cd41b47f2686837 · split digest `863006530c9d4348` · runs scored: 600

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (305) | TP 240 | FN 65 |
| negative units (973) | FP 53 | TN 920 |

recall 0.787 (95% CI 0.738–0.829) · precision 0.819 · F1 0.803 · FPR 0.054 (95% CI 0.042–0.071) · FDR 0.181

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (305) | TP 237 | FN 68 |
| negative units (973) | FP 53 | TN 920 |

recall 0.777 (95% CI 0.727–0.820) · precision 0.817 · F1 0.797 · FPR 0.054 (95% CI 0.042–0.071) · FDR 0.183

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (305) | TP 105 | FN 200 |
| negative units (973) | FP 670 | TN 303 |

recall 0.344 (95% CI 0.293–0.399) · precision 0.136 · F1 0.194 · FPR 0.689 (95% CI 0.659–0.717) · FDR 0.865

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 600 · TP 214 FN 50 FP 40 TN 296 · recall 0.811 · precision 0.843 · F1 0.826 · FPR 0.119

**Predicted incidents**: 290 total; 237 attributed to a coordinated instance, 53 to a benign/single instance, 0 to background only; incident precision 0.817. True incidents that also absorbed benign/single events: 18.

**Observability**: 271 of 305 positive units had their minimum defining evidence delivered (share 0.888). Recall on observable units 0.864 (234/271); on unobservable units 0.176 (6/34).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 226.9 / 1977.4 / 2883.3 (n=240) |
| chain wait (trigger event − first event, true time) | 181.7 / 1977.1 / 2917.1 (n=230) |
| delivery delay of the trigger event | 1.4 / 168.9 / 242.4 (n=230) |
| excess over minimum defining evidence | 0.0 / 10.4 / 15.6 (n=234) |

Trigger event belongs to the instance in 0.958 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 25.3 / 246.2 / 277.7 (n=69) |
| normal | 182.3 / 551.4 / 610.3 (n=90) |
| slow | 750.9 / 1826.9 / 1924.9 (n=47) |
| very_slow | 2206.7 / 5330.4 / 6244.9 (n=34) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 125.4 / 1695.5 / 2583.3 (n=84) |
| delayed | 284.2 / 2112.5 / 3016.1 (n=88) |
| missing | 224.8 / 2071.9 / 3948.4 (n=68) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.850.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| audit_identity_abuse | 0.824 | 14 / 17 | 0.590–0.938 | 624.1 / 2206.7 / 3746.1 (n=14) |
| beacon_then_relay | 0.800 | 20 / 25 | 0.609–0.911 | 516.7 / 4374.8 / 4783.2 (n=20) |
| credential_handoff | 0.900 | 18 / 20 | 0.699–0.972 | 224.8 / 884.6 / 2735.4 (n=18) |
| dns_shared_infra_relay | 0.115 | 3 / 26 | 0.040–0.290 | 511.8 / 608.3 / 608.3 (n=3) |
| dns_staging | 0.778 | 14 / 18 | 0.548–0.910 | 267.9 / 2071.9 / 2868.6 (n=14) |
| dns_tunnel_relay | 0.364 | 8 / 22 | 0.197–0.571 | 61.0 / 2112.5 / 2112.5 (n=8) |
| fanout_exec | 0.967 | 29 / 30 | 0.833–0.994 | 138.9 / 971.2 / 2036.5 (n=29) |
| lineage_pivot | 0.958 | 23 / 24 | 0.798–0.993 | 51.4 / 277.7 / 303.6 (n=23) |
| long_relay | 0.909 | 20 / 22 | 0.722–0.975 | 610.3 / 4107.8 / 6244.9 (n=20) |
| maintenance_relay_abuse | 0.824 | 14 / 17 | 0.590–0.938 | 219.6 / 1743.8 / 1977.4 (n=14) |
| partial_chain | 0.857 | 30 / 35 | 0.706–0.937 | 174.9 / 1960.2 / 2583.3 (n=30) |
| script_drop_exec | 0.967 | 29 / 30 | 0.833–0.994 | 157.1 / 1744.4 / 2883.3 (n=29) |
| staged_exfil | 0.947 | 18 / 19 | 0.754–0.991 | 183.1 / 1931.7 / 6002.0 (n=18) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.032 | 1 / 31 | 0.006–0.162 |
| background | 0.000 | 0 / 600 | 0.000–0.006 |
| backup_handoff | 0.250 | 4 / 16 | 0.102–0.495 |
| bulk_sync | 0.130 | 3 / 23 | 0.045–0.321 |
| cdn_reuse | 0.000 | 0 / 23 | 0.000–0.143 |
| ci_artifact_relay | 0.897 | 26 / 29 | 0.736–0.964 |
| config_rollout | 0.080 | 2 / 25 | 0.022–0.250 |
| deploy_identity | 0.133 | 2 / 15 | 0.037–0.379 |
| ir_sweep | 0.080 | 2 / 25 | 0.022–0.250 |
| key_rotation | 0.038 | 1 / 26 | 0.007–0.189 |
| scheduled_audit | 0.000 | 0 / 13 | 0.000–0.228 |
| shared_dataset | 0.125 | 3 / 24 | 0.043–0.310 |
| solo_exfil | 0.130 | 6 / 46 | 0.061–0.257 |
| solo_privesc | 0.032 | 2 / 63 | 0.009–0.109 |
| status_probe_burst | 0.071 | 1 / 14 | 0.013–0.315 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.849 | 84 / 99 | 0.765–0.906 | 125.4 / 1695.5 / 2583.3 (n=84) |
| delayed | 0.889 | 88 / 99 | 0.812–0.937 | 284.2 / 2112.5 / 3016.1 (n=88) |
| missing | 0.635 | 68 / 107 | 0.541–0.721 | 224.8 / 2071.9 / 3948.4 (n=68) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.073 | 23 / 316 | 0.049–0.107 |
| delayed | 0.063 | 22 / 349 | 0.042–0.094 |
| missing | 0.026 | 8 / 308 | 0.013–0.050 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.889 | 24 / 27 | 0.719–0.962 | 64.9 / 1374.2 / 2150.4 (n=24) |
| clock_skew_heavy | 0.771 | 27 / 35 | 0.610–0.879 | 138.7 / 1119.6 / 1960.2 (n=27) |
| collector_outage | 0.767 | 23 / 30 | 0.591–0.882 | 157.1 / 1640.3 / 1826.9 (n=23) |
| dns_blind | 0.739 | 17 / 23 | 0.535–0.875 | 336.0 / 2071.9 / 6002.0 (n=17) |
| dns_late | 0.885 | 23 / 26 | 0.710–0.960 | 346.7 / 2112.5 / 3606.6 (n=23) |
| duplicates | 0.892 | 33 / 37 | 0.753–0.957 | 182.3 / 1931.7 / 2883.3 (n=33) |
| host_lag | 0.893 | 25 / 28 | 0.728–0.963 | 264.1 / 1669.4 / 1743.8 (n=25) |
| key_step_missing | 0.393 | 11 / 28 | 0.236–0.576 | 138.9 / 766.1 / 2036.5 (n=11) |
| late_heavy | 0.938 | 15 / 16 | 0.717–0.989 | 580.4 / 1744.4 / 3746.1 (n=15) |
| lossy | 0.654 | 17 / 26 | 0.462–0.806 | 516.7 / 3948.4 / 4107.8 (n=17) |
| out_of_order | 0.862 | 25 / 29 | 0.694–0.945 | 226.9 / 2868.6 / 3016.1 (n=25) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.095 | 9 / 95 | 0.051–0.170 |
| clock_skew_heavy | 0.054 | 6 / 110 | 0.025–0.114 |
| collector_outage | 0.037 | 3 / 81 | 0.013–0.103 |
| dns_blind | 0.014 | 1 / 71 | 0.003–0.076 |
| dns_late | 0.068 | 6 / 88 | 0.032–0.141 |
| duplicates | 0.072 | 8 / 111 | 0.037–0.136 |
| host_lag | 0.083 | 8 / 97 | 0.042–0.154 |
| key_step_missing | 0.025 | 2 / 80 | 0.007–0.087 |
| late_heavy | 0.072 | 6 / 83 | 0.034–0.149 |
| lossy | 0.026 | 2 / 76 | 0.007–0.091 |
| out_of_order | 0.025 | 2 / 81 | 0.007–0.086 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.842 | 69 / 82 | 0.747–0.905 | 25.3 / 246.2 / 277.7 (n=69) |
| normal | 0.732 | 90 / 123 | 0.647–0.802 | 182.3 / 551.4 / 610.3 (n=90) |
| slow | 0.770 | 47 / 61 | 0.651–0.858 | 750.9 / 1826.9 / 1924.9 (n=47) |
| very_slow | 0.872 | 34 / 39 | 0.733–0.944 | 2206.7 / 5330.4 / 6244.9 (n=34) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.736 | 170 / 231 | 0.676–0.789 | 200.0 / 1960.2 / 2868.6 (n=170) |
| 3 | 0.920 | 23 / 25 | 0.750–0.978 | 279.2 / 971.2 / 1931.7 (n=23) |
| 4 | 0.923 | 24 / 26 | 0.759–0.979 | 444.4 / 2036.5 / 6002.0 (n=24) |
| 5 | 1.000 | 23 / 23 | 0.857–1.000 | 336.0 / 3606.6 / 4107.8 (n=23) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.771 | 118 / 153 | 0.699–0.831 | 276.4 / 2044.7 / 2868.6 (n=118) |
| True | 0.803 | 122 / 152 | 0.732–0.858 | 194.9 / 1977.4 / 3590.2 (n=122) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.024 | 14 / 591 | 0.014–0.039 |
| True | 0.102 | 39 / 382 | 0.076–0.137 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

765479 delivered events in 91.734 s: 119.84 µs per event; per-event p50 0.1 ms; worst single event 120.6963 ms.

| stage | µs per event |
|---|---:|
| incident | 0.28 |
| merge | 2.97 |
| normalise | 35.7 |
| relate | 27.95 |
| rescore | 8.09 |
| score | 38.61 |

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
