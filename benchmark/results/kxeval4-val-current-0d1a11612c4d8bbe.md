# kxeval results: split `val`, detector `current` (0d1a11612c4d8bbe)

Dataset kxeval-4 · generator 4.0.0 · scenario set 3cd41b47f2686837 · split digest `2cc8a6088718be40` · runs scored: 300

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (152) | TP 125 | FN 27 |
| negative units (515) | FP 41 | TN 474 |

recall 0.822 (95% CI 0.754–0.875) · precision 0.753 · F1 0.786 · FPR 0.080 (95% CI 0.059–0.106) · FDR 0.247

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (152) | TP 119 | FN 33 |
| negative units (515) | FP 41 | TN 474 |

recall 0.783 (95% CI 0.711–0.841) · precision 0.744 · F1 0.763 · FPR 0.080 (95% CI 0.059–0.106) · FDR 0.256

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (152) | TP 46 | FN 106 |
| negative units (515) | FP 344 | TN 171 |

recall 0.303 (95% CI 0.235–0.380) · precision 0.118 · F1 0.170 · FPR 0.668 (95% CI 0.626–0.707) · FDR 0.882

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 300 · TP 108 FN 20 FP 28 TN 144 · recall 0.844 · precision 0.794 · F1 0.818 · FPR 0.163

**Predicted incidents**: 164 total; 123 attributed to a coordinated instance, 41 to a benign/single instance, 0 to background only; incident precision 0.750. True incidents that also absorbed benign/single events: 13.

**Observability**: 133 of 152 positive units had their minimum defining evidence delivered (share 0.875). Recall on observable units 0.910 (121/133); on unobservable units 0.210 (4/19).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 232.2 / 2007.4 / 2811.1 (n=125) |
| chain wait (trigger event − first event, true time) | 210.4 / 2276.6 / 2709.5 (n=117) |
| delivery delay of the trigger event | 1.4 / 221.1 / 439.1 (n=117) |
| excess over minimum defining evidence | 0.0 / 12.8 / 16.3 (n=121) |

Trigger event belongs to the instance in 0.936 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 30.1 / 297.7 / 490.4 (n=35) |
| normal | 215.2 / 398.2 / 518.7 (n=47) |
| slow | 811.4 / 1168.9 / 1520.9 (n=27) |
| very_slow | 2616.5 / 3225.2 / 3389.2 (n=16) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 212.2 / 2616.5 / 2709.9 (n=28) |
| delayed | 314.5 / 2007.4 / 3074.7 (n=61) |
| missing | 173.4 / 1083.6 / 2423.3 (n=36) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.848.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| audit_identity_abuse | 0.909 | 10 / 11 | 0.623–0.984 | 255.5 / 1083.6 / 2577.5 (n=10) |
| beacon_then_relay | 0.812 | 13 / 16 | 0.570–0.934 | 325.0 / 811.4 / 1525.3 (n=13) |
| credential_handoff | 0.900 | 9 / 10 | 0.596–0.982 | 221.1 / 2423.3 / 2423.3 (n=9) |
| dns_shared_infra_relay | 0.389 | 7 / 18 | 0.203–0.614 | 396.0 / 2616.5 / 2616.5 (n=7) |
| dns_staging | 0.615 | 8 / 13 | 0.355–0.823 | 163.8 / 859.2 / 859.2 (n=8) |
| fanout_exec | 1.000 | 18 / 18 | 0.824–1.000 | 173.4 / 739.7 / 2709.9 (n=18) |
| lineage_pivot | 0.923 | 12 / 13 | 0.667–0.986 | 32.7 / 112.9 / 230.8 (n=12) |
| partial_chain | 0.846 | 11 / 13 | 0.578–0.957 | 202.7 / 3225.2 / 3389.2 (n=11) |
| script_drop_exec | 0.955 | 21 / 22 | 0.782–0.992 | 661.8 / 2905.3 / 3074.7 (n=21) |
| staged_exfil | 0.889 | 16 / 18 | 0.672–0.969 | 229.4 / 1520.9 / 2811.1 (n=16) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.588 | 10 / 17 | 0.360–0.784 |
| background | 0.000 | 0 / 300 | 0.000–0.013 |
| backup_handoff | 0.143 | 2 / 14 | 0.040–0.399 |
| bulk_sync | 0.286 | 6 / 21 | 0.138–0.500 |
| cdn_reuse | 0.000 | 0 / 16 | 0.000–0.194 |
| config_rollout | 0.111 | 2 / 18 | 0.031–0.328 |
| deploy_identity | 0.000 | 0 / 14 | 0.000–0.215 |
| key_rotation | 0.100 | 1 / 10 | 0.018–0.404 |
| scheduled_audit | 0.000 | 0 / 10 | 0.000–0.278 |
| shared_dataset | 0.391 | 9 / 23 | 0.222–0.592 |
| solo_exfil | 0.276 | 8 / 29 | 0.147–0.457 |
| solo_privesc | 0.048 | 1 / 21 | 0.009–0.227 |
| status_probe_burst | 0.091 | 2 / 22 | 0.025–0.278 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.824 | 28 / 34 | 0.665–0.916 | 212.2 / 2616.5 / 2709.9 (n=28) |
| delayed | 0.910 | 61 / 67 | 0.818–0.958 | 314.5 / 2007.4 / 3074.7 (n=61) |
| missing | 0.706 | 36 / 51 | 0.570–0.813 | 173.4 / 1083.6 / 2423.3 (n=36) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.087 | 11 / 127 | 0.049–0.148 |
| delayed | 0.071 | 14 / 198 | 0.043–0.115 |
| missing | 0.084 | 16 / 190 | 0.052–0.132 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.750 | 9 / 12 | 0.468–0.911 | 102.6 / 2811.1 / 2811.1 (n=9) |
| clock_skew_heavy | 0.889 | 8 / 9 | 0.565–0.980 | 208.7 / 2709.9 / 2709.9 (n=8) |
| collector_outage | 0.600 | 6 / 10 | 0.313–0.832 | 215.2 / 661.8 / 661.8 (n=6) |
| dns_blind | 0.944 | 17 / 18 | 0.742–0.990 | 165.8 / 1083.6 / 2857.0 (n=17) |
| dns_late | 0.875 | 14 / 16 | 0.640–0.965 | 297.7 / 1073.5 / 1168.9 (n=14) |
| duplicates | 0.846 | 11 / 13 | 0.578–0.957 | 232.2 / 859.2 / 934.7 (n=11) |
| host_lag | 1.000 | 22 / 22 | 0.851–1.000 | 167.6 / 1086.5 / 1157.7 (n=22) |
| key_step_missing | 0.500 | 5 / 10 | 0.237–0.763 | 295.1 / 1520.9 / 1520.9 (n=5) |
| late_heavy | 0.812 | 13 / 16 | 0.570–0.934 | 645.7 / 3225.2 / 3389.2 (n=13) |
| lossy | 0.615 | 8 / 13 | 0.355–0.823 | 211.5 / 2423.3 / 2423.3 (n=8) |
| out_of_order | 0.923 | 12 / 13 | 0.667–0.986 | 274.0 / 2007.4 / 2577.5 (n=12) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.070 | 3 / 43 | 0.024–0.186 |
| clock_skew_heavy | 0.037 | 1 / 27 | 0.007–0.183 |
| collector_outage | 0.075 | 4 / 53 | 0.030–0.179 |
| dns_blind | 0.167 | 6 / 36 | 0.079–0.319 |
| dns_late | 0.065 | 3 / 46 | 0.022–0.175 |
| duplicates | 0.123 | 7 / 57 | 0.061–0.233 |
| host_lag | 0.068 | 4 / 59 | 0.027–0.162 |
| key_step_missing | 0.052 | 3 / 58 | 0.018–0.141 |
| late_heavy | 0.089 | 4 / 45 | 0.035–0.207 |
| lossy | 0.070 | 3 / 43 | 0.024–0.186 |
| out_of_order | 0.062 | 3 / 48 | 0.021–0.168 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.897 | 35 / 39 | 0.764–0.959 | 30.1 / 297.7 / 490.4 (n=35) |
| normal | 0.758 | 47 / 62 | 0.638–0.848 | 215.2 / 398.2 / 518.7 (n=47) |
| slow | 0.844 | 27 / 32 | 0.682–0.931 | 811.4 / 1168.9 / 1520.9 (n=27) |
| very_slow | 0.842 | 16 / 19 | 0.624–0.945 | 2616.5 / 3225.2 / 3389.2 (n=16) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.776 | 90 / 116 | 0.692–0.842 | 253.8 / 2423.3 / 2905.3 (n=90) |
| 3 | 0.944 | 17 / 18 | 0.742–0.990 | 229.4 / 1070.4 / 1520.9 (n=17) |
| 4 | 1.000 | 10 / 10 | 0.723–1.000 | 155.0 / 718.5 / 2811.1 (n=10) |
| 5 | 1.000 | 8 / 8 | 0.676–1.000 | 211.5 / 2709.9 / 2709.9 (n=8) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.849 | 56 / 66 | 0.743–0.916 | 274.0 / 1086.5 / 2577.5 (n=56) |
| True | 0.802 | 69 / 86 | 0.706–0.873 | 211.5 / 2616.5 / 3074.7 (n=69) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.042 | 12 / 289 | 0.024–0.071 |
| True | 0.128 | 29 / 226 | 0.091–0.178 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

388767 delivered events in 49.223 s: 126.61 µs per event; per-event p50 0.1 ms; worst single event 190.0016 ms.

| stage | µs per event |
|---|---:|
| incident | 0.32 |
| merge | 3.38 |
| normalise | 36.7 |
| relate | 32.03 |
| rescore | 8.62 |
| score | 39.36 |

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
