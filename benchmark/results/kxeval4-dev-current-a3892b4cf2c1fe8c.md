# kxeval results: split `dev`, detector `current` (a3892b4cf2c1fe8c)

Dataset kxeval-4 · generator 4.0.0 · scenario set 3cd41b47f2686837 · split digest `bc3b130f165ed253` · runs scored: 300

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (155) | TP 129 | FN 26 |
| negative units (503) | FP 45 | TN 458 |

recall 0.832 (95% CI 0.766–0.883) · precision 0.741 · F1 0.784 · FPR 0.089 (95% CI 0.068–0.118) · FDR 0.259

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (155) | TP 122 | FN 33 |
| negative units (503) | FP 45 | TN 458 |

recall 0.787 (95% CI 0.716–0.844) · precision 0.731 · F1 0.758 · FPR 0.089 (95% CI 0.068–0.118) · FDR 0.270

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (155) | TP 38 | FN 117 |
| negative units (503) | FP 343 | TN 160 |

recall 0.245 (95% CI 0.184–0.319) · precision 0.100 · F1 0.142 · FPR 0.682 (95% CI 0.640–0.721) · FDR 0.900

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 300 · TP 114 FN 23 FP 31 TN 132 · recall 0.832 · precision 0.786 · F1 0.808 · FPR 0.190

**Predicted incidents**: 171 total; 126 attributed to a coordinated instance, 44 to a benign/single instance, 1 to background only; incident precision 0.737. True incidents that also absorbed benign/single events: 13.

**Observability**: 137 of 155 positive units had their minimum defining evidence delivered (share 0.884). Recall on observable units 0.876 (120/137); on unobservable units 0.500 (9/18).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 161.6 / 1663.1 / 2101.6 (n=129) |
| chain wait (trigger event − first event, true time) | 175.6 / 1730.6 / 2128.5 (n=116) |
| delivery delay of the trigger event | 1.2 / 2.0 / 156.5 (n=116) |
| excess over minimum defining evidence | 0.0 / 12.6 / 14.9 (n=120) |

Trigger event belongs to the instance in 0.899 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 17.6 / 57.5 / 110.0 (n=41) |
| normal | 208.6 / 349.0 / 453.5 (n=54) |
| slow | 736.8 / 1995.8 / 2101.6 (n=19) |
| very_slow | 2042.5 / 3014.7 / 3613.8 (n=15) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 176.0 / 1371.3 / 2859.6 (n=32) |
| delayed | 190.7 / 1731.0 / 2410.8 (n=45) |
| missing | 147.4 / 1181.7 / 1995.8 (n=52) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.853.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| audit_identity_abuse | 1.000 | 9 / 9 | 0.701–1.000 | 235.0 / 3014.7 / 3014.7 (n=9) |
| beacon_then_relay | 0.929 | 13 / 14 | 0.685–0.987 | 175.2 / 1995.8 / 3613.8 (n=13) |
| credential_handoff | 0.882 | 15 / 17 | 0.657–0.967 | 305.7 / 800.3 / 830.3 (n=15) |
| dns_shared_infra_relay | 0.286 | 4 / 14 | 0.117–0.546 | -132.1 / 15.6 / 15.6 (n=4) |
| dns_staging | 0.600 | 12 / 20 | 0.387–0.781 | 110.2 / 1004.8 / 2130.4 (n=12) |
| fanout_exec | 1.000 | 22 / 22 | 0.851–1.000 | 155.0 / 1783.2 / 2042.5 (n=22) |
| lineage_pivot | 1.000 | 17 / 17 | 0.816–1.000 | 40.0 / 67.1 / 474.7 (n=17) |
| partial_chain | 1.000 | 12 / 12 | 0.757–1.000 | 176.0 / 1662.9 / 2410.8 (n=12) |
| script_drop_exec | 0.882 | 15 / 17 | 0.657–0.967 | 151.8 / 303.9 / 311.1 (n=15) |
| staged_exfil | 0.769 | 10 / 13 | 0.497–0.918 | 261.1 / 2101.6 / 2630.3 (n=10) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.632 | 12 / 19 | 0.410–0.808 |
| background | 0.003 | 1 / 300 | 0.001–0.019 |
| backup_handoff | 0.318 | 7 / 22 | 0.164–0.527 |
| bulk_sync | 0.467 | 7 / 15 | 0.248–0.699 |
| cdn_reuse | 0.000 | 0 / 12 | 0.000–0.242 |
| config_rollout | 0.091 | 1 / 11 | 0.016–0.377 |
| deploy_identity | 0.062 | 1 / 16 | 0.011–0.283 |
| key_rotation | 0.059 | 1 / 17 | 0.011–0.270 |
| scheduled_audit | 0.000 | 0 / 8 | 0.000–0.324 |
| shared_dataset | 0.625 | 10 / 16 | 0.386–0.815 |
| solo_exfil | 0.222 | 4 / 18 | 0.090–0.452 |
| solo_privesc | 0.000 | 0 / 24 | 0.000–0.138 |
| status_probe_burst | 0.040 | 1 / 25 | 0.007–0.195 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.821 | 32 / 39 | 0.673–0.910 | 176.0 / 1371.3 / 2859.6 (n=32) |
| delayed | 0.882 | 45 / 51 | 0.766–0.945 | 190.7 / 1731.0 / 2410.8 (n=45) |
| missing | 0.800 | 52 / 65 | 0.687–0.879 | 147.4 / 1181.7 / 1995.8 (n=52) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.072 | 10 / 138 | 0.040–0.128 |
| delayed | 0.123 | 23 / 187 | 0.083–0.178 |
| missing | 0.067 | 12 / 178 | 0.039–0.114 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.938 | 15 / 16 | 0.717–0.989 | 291.7 / 2859.6 / 3014.7 (n=15) |
| clock_skew_heavy | 0.643 | 9 / 14 | 0.388–0.837 | 17.7 / 2065.2 / 2065.2 (n=9) |
| collector_outage | 0.667 | 14 / 21 | 0.454–0.828 | 261.1 / 1210.3 / 2101.6 (n=14) |
| dns_blind | 1.000 | 11 / 11 | 0.741–1.000 | 15.0 / 453.5 / 830.3 (n=11) |
| dns_late | 0.857 | 12 / 14 | 0.601–0.960 | 57.5 / 279.7 / 2130.4 (n=12) |
| duplicates | 0.889 | 8 / 9 | 0.565–0.980 | 55.3 / 269.9 / 269.9 (n=8) |
| host_lag | 1.000 | 16 / 16 | 0.806–1.000 | 271.7 / 2630.3 / 3613.8 (n=16) |
| key_step_missing | 0.733 | 11 / 15 | 0.480–0.891 | 155.0 / 1181.7 / 1783.2 (n=11) |
| late_heavy | 0.875 | 7 / 8 | 0.529–0.978 | 269.4 / 908.7 / 908.7 (n=7) |
| lossy | 0.889 | 16 / 18 | 0.672–0.969 | 68.7 / 1995.8 / 2042.5 (n=16) |
| out_of_order | 0.769 | 10 / 13 | 0.497–0.918 | 190.7 / 1662.9 / 2410.8 (n=10) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.075 | 4 / 53 | 0.030–0.179 |
| clock_skew_heavy | 0.022 | 1 / 46 | 0.004–0.113 |
| collector_outage | 0.059 | 3 / 51 | 0.020–0.159 |
| dns_blind | 0.059 | 2 / 34 | 0.016–0.191 |
| dns_late | 0.081 | 3 / 37 | 0.028–0.213 |
| duplicates | 0.128 | 5 / 39 | 0.056–0.267 |
| host_lag | 0.159 | 10 / 63 | 0.089–0.268 |
| key_step_missing | 0.080 | 4 / 50 | 0.032–0.188 |
| late_heavy | 0.130 | 7 / 54 | 0.064–0.244 |
| lossy | 0.070 | 3 / 43 | 0.024–0.186 |
| out_of_order | 0.091 | 3 / 33 | 0.031–0.236 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.891 | 41 / 46 | 0.770–0.953 | 17.6 / 57.5 / 110.0 (n=41) |
| normal | 0.900 | 54 / 60 | 0.798–0.953 | 208.6 / 349.0 / 453.5 (n=54) |
| slow | 0.731 | 19 / 26 | 0.539–0.863 | 736.8 / 1995.8 / 2101.6 (n=19) |
| very_slow | 0.652 | 15 / 23 | 0.449–0.812 | 2042.5 / 3014.7 / 3613.8 (n=15) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.809 | 93 / 115 | 0.727–0.870 | 110.2 / 1210.3 / 2410.8 (n=93) |
| 3 | 0.833 | 15 / 18 | 0.608–0.942 | 258.3 / 851.0 / 1181.7 (n=15) |
| 4 | 0.923 | 12 / 13 | 0.667–0.986 | 291.7 / 2065.2 / 2101.6 (n=12) |
| 5 | 1.000 | 9 / 9 | 0.701–1.000 | 242.9 / 2042.5 / 2042.5 (n=9) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.764 | 55 / 72 | 0.654–0.847 | 190.7 / 1371.3 / 2101.6 (n=55) |
| True | 0.892 | 74 / 83 | 0.807–0.942 | 151.0 / 1731.0 / 2410.8 (n=74) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.064 | 19 / 296 | 0.042–0.098 |
| True | 0.126 | 26 / 207 | 0.087–0.178 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

365415 delivered events in 41.355 s: 113.17 µs per event; per-event p50 0.1 ms; worst single event 137.7725 ms.

| stage | µs per event |
|---|---:|
| incident | 0.3 |
| merge | 2.7 |
| normalise | 35.62 |
| relate | 23.04 |
| rescore | 7.76 |
| score | 37.8 |

## Missed positive units (dev only)

| run | family | timing | condition | observable |
|---|---|---|---|---|
| dev-0009 | dns_shared_infra_relay | normal | clock_skew_heavy | True |
| dev-0025 | dns_shared_infra_relay | normal | dns_late | True |
| dev-0029 | script_drop_exec | slow | collector_outage | False |
| dev-0035 | dns_shared_infra_relay | slow | clock_skew_heavy | True |
| dev-0059 | staged_exfil | slow | lossy | False |
| dev-0072 | dns_staging | slow | out_of_order | True |
| dev-0073 | dns_staging | fast | late_heavy | True |
| dev-0081 | script_drop_exec | very_slow | collector_outage | False |
| dev-0089 | dns_staging | slow | lossy | True |
| dev-0094 | dns_shared_infra_relay | normal | clock_skew_heavy | True |
| dev-0109 | staged_exfil | very_slow | collector_outage | True |
| dev-0121 | dns_shared_infra_relay | fast | duplicates | True |
| dev-0153 | credential_handoff | very_slow | collector_outage | False |
| dev-0158 | dns_staging | fast | out_of_order | True |
| dev-0173 | dns_staging | fast | out_of_order | True |
| dev-0175 | staged_exfil | very_slow | collector_outage | True |
| dev-0186 | dns_shared_infra_relay | very_slow | clock_skew_heavy | True |
| dev-0212 | dns_staging | very_slow | clean | True |
| dev-0218 | dns_staging | very_slow | key_step_missing | False |
| dev-0219 | beacon_then_relay | normal | key_step_missing | False |
| dev-0221 | dns_shared_infra_relay | normal | collector_outage | True |
| dev-0227 | credential_handoff | normal | key_step_missing | False |
| dev-0257 | dns_staging | fast | key_step_missing | False |
| dev-0262 | dns_shared_infra_relay | slow | collector_outage | False |
| dev-0263 | dns_shared_infra_relay | very_slow | clock_skew_heavy | True |
| dev-0291 | dns_shared_infra_relay | slow | dns_late | True |

## Flagged negative units (dev only)

| run | family | condition |
|---|---|---|
| dev-0007 | backup_handoff | host_lag |
| dev-0017 | backup_handoff | lossy |
| dev-0022 | shared_dataset | out_of_order |
| dev-0040 | bulk_sync | host_lag |
| dev-0041 | solo_exfil | out_of_order |
| dev-0045 | shared_dataset | dns_late |
| dev-0046 | shared_dataset | key_step_missing |
| dev-0047 | backup_handoff | dns_late |
| dev-0058 | bulk_sync | late_heavy |
| dev-0064 | audit_sweep | key_step_missing |
| dev-0066 | shared_dataset | host_lag |
| dev-0085 | backup_handoff | host_lag |
| dev-0088 | key_rotation | late_heavy |
| dev-0092 | deploy_identity | lossy |
| dev-0094 | audit_sweep | clock_skew_heavy |
| dev-0096 | backup_handoff | late_heavy |
| dev-0098 | solo_exfil | late_heavy |
| dev-0103 | bulk_sync | collector_outage |
| dev-0106 | audit_sweep | clean |
| dev-0107 | shared_dataset | dns_blind |
| dev-0113 | solo_exfil | collector_outage |
| dev-0119 | audit_sweep | host_lag |
| dev-0123 | backup_handoff | host_lag |
| dev-0127 | audit_sweep | clean |
| dev-0141 | bulk_sync | duplicates |
| dev-0149 | solo_exfil | out_of_order |
| dev-0155 | shared_dataset | duplicates |
| dev-0156 | audit_sweep | late_heavy |
| dev-0169 | config_rollout | dns_late |
| dev-0180 | shared_dataset | host_lag |
| dev-0200 | audit_sweep | dns_blind |
| dev-0211 | backup_handoff | clean |
| dev-0217 | bulk_sync | host_lag |
| dev-0248 | shared_dataset | late_heavy |
| dev-0251 | audit_sweep | key_step_missing |
| dev-0253 | shared_dataset | clean |
| dev-0255 | bulk_sync | key_step_missing |
| dev-0259 | audit_sweep | duplicates |
| dev-0259 | bulk_sync | duplicates |
| dev-0270 | audit_sweep | host_lag |
| dev-0271 | status_probe_burst | lossy |
| dev-0278 | background | collector_outage |
| dev-0290 | audit_sweep | late_heavy |
| dev-0292 | audit_sweep | duplicates |
| dev-0295 | shared_dataset | host_lag |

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
