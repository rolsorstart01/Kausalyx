# kxeval results: split `val`, detector `current` (be60308fddbc6cfe)

Dataset kxeval-4 · generator 4.0.0 · scenario set 3cd41b47f2686837 · split digest `2cc8a6088718be40` · runs scored: 300

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (152) | TP 124 | FN 28 |
| negative units (515) | FP 16 | TN 499 |

recall 0.816 (95% CI 0.747–0.869) · precision 0.886 · F1 0.849 · FPR 0.031 (95% CI 0.019–0.050) · FDR 0.114

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (152) | TP 118 | FN 34 |
| negative units (515) | FP 16 | TN 499 |

recall 0.776 (95% CI 0.704–0.835) · precision 0.881 · F1 0.825 · FPR 0.031 (95% CI 0.019–0.050) · FDR 0.119

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (152) | TP 46 | FN 106 |
| negative units (515) | FP 344 | TN 171 |

recall 0.303 (95% CI 0.235–0.380) · precision 0.118 · F1 0.170 · FPR 0.668 (95% CI 0.626–0.707) · FDR 0.882

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 300 · TP 107 FN 21 FP 13 TN 159 · recall 0.836 · precision 0.892 · F1 0.863 · FPR 0.076

**Predicted incidents**: 136 total; 120 attributed to a coordinated instance, 16 to a benign/single instance, 0 to background only; incident precision 0.882. True incidents that also absorbed benign/single events: 11.

**Observability**: 133 of 152 positive units had their minimum defining evidence delivered (share 0.875). Recall on observable units 0.902 (120/133); on unobservable units 0.210 (4/19).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 232.2 / 2423.3 / 2857.0 (n=124) |
| chain wait (trigger event − first event, true time) | 210.7 / 2357.2 / 2781.2 (n=117) |
| delivery delay of the trigger event | 1.4 / 221.1 / 439.1 (n=117) |
| excess over minimum defining evidence | 0.0 / 11.5 / 14.9 (n=120) |

Trigger event belongs to the instance in 0.944 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 30.1 / 297.7 / 490.4 (n=35) |
| normal | 212.2 / 381.0 / 473.1 (n=46) |
| slow | 811.4 / 1168.9 / 1520.9 (n=27) |
| very_slow | 2709.9 / 3389.2 / 4629.8 (n=16) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 212.2 / 2616.5 / 2709.9 (n=28) |
| delayed | 314.5 / 2007.4 / 3074.7 (n=61) |
| missing | 211.5 / 1520.9 / 2857.0 (n=35) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.855.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| audit_identity_abuse | 0.909 | 10 / 11 | 0.623–0.984 | 255.5 / 1083.6 / 2577.5 (n=10) |
| beacon_then_relay | 0.812 | 13 / 16 | 0.570–0.934 | 361.3 / 1525.3 / 4629.8 (n=13) |
| credential_handoff | 0.900 | 9 / 10 | 0.596–0.982 | 221.1 / 2423.3 / 2423.3 (n=9) |
| dns_shared_infra_relay | 0.389 | 7 / 18 | 0.203–0.614 | 396.0 / 2616.5 / 2616.5 (n=7) |
| dns_staging | 0.615 | 8 / 13 | 0.355–0.823 | 163.8 / 859.2 / 859.2 (n=8) |
| fanout_exec | 1.000 | 18 / 18 | 0.824–1.000 | 173.4 / 739.7 / 2709.9 (n=18) |
| lineage_pivot | 0.923 | 12 / 13 | 0.667–0.986 | 32.7 / 112.9 / 230.8 (n=12) |
| partial_chain | 0.846 | 11 / 13 | 0.578–0.957 | 202.7 / 3225.2 / 3389.2 (n=11) |
| script_drop_exec | 0.955 | 21 / 22 | 0.782–0.992 | 661.8 / 2905.3 / 3074.7 (n=21) |
| staged_exfil | 0.833 | 15 / 18 | 0.608–0.942 | 229.4 / 1520.9 / 2811.1 (n=15) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.000 | 0 / 17 | 0.000–0.184 |
| background | 0.000 | 0 / 300 | 0.000–0.013 |
| backup_handoff | 0.143 | 2 / 14 | 0.040–0.399 |
| bulk_sync | 0.286 | 6 / 21 | 0.138–0.500 |
| cdn_reuse | 0.000 | 0 / 16 | 0.000–0.194 |
| config_rollout | 0.111 | 2 / 18 | 0.031–0.328 |
| deploy_identity | 0.000 | 0 / 14 | 0.000–0.215 |
| key_rotation | 0.100 | 1 / 10 | 0.018–0.404 |
| scheduled_audit | 0.000 | 0 / 10 | 0.000–0.278 |
| shared_dataset | 0.043 | 1 / 23 | 0.008–0.210 |
| solo_exfil | 0.035 | 1 / 29 | 0.006–0.172 |
| solo_privesc | 0.048 | 1 / 21 | 0.009–0.227 |
| status_probe_burst | 0.091 | 2 / 22 | 0.025–0.278 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.824 | 28 / 34 | 0.665–0.916 | 212.2 / 2616.5 / 2709.9 (n=28) |
| delayed | 0.910 | 61 / 67 | 0.818–0.958 | 314.5 / 2007.4 / 3074.7 (n=61) |
| missing | 0.686 | 35 / 51 | 0.550–0.797 | 211.5 / 1520.9 / 2857.0 (n=35) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.047 | 6 / 127 | 0.022–0.099 |
| delayed | 0.025 | 5 / 198 | 0.011–0.058 |
| missing | 0.026 | 5 / 190 | 0.011–0.060 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.750 | 9 / 12 | 0.468–0.911 | 102.6 / 2811.1 / 2811.1 (n=9) |
| clock_skew_heavy | 0.889 | 8 / 9 | 0.565–0.980 | 208.7 / 2709.9 / 2709.9 (n=8) |
| collector_outage | 0.600 | 6 / 10 | 0.313–0.832 | 215.2 / 661.8 / 661.8 (n=6) |
| dns_blind | 0.944 | 17 / 18 | 0.742–0.990 | 169.8 / 2857.0 / 4629.8 (n=17) |
| dns_late | 0.875 | 14 / 16 | 0.640–0.965 | 297.7 / 1073.5 / 1168.9 (n=14) |
| duplicates | 0.846 | 11 / 13 | 0.578–0.957 | 232.2 / 859.2 / 934.7 (n=11) |
| host_lag | 1.000 | 22 / 22 | 0.851–1.000 | 167.6 / 1086.5 / 1157.7 (n=22) |
| key_step_missing | 0.500 | 5 / 10 | 0.237–0.763 | 295.1 / 1520.9 / 1520.9 (n=5) |
| late_heavy | 0.812 | 13 / 16 | 0.570–0.934 | 645.7 / 3225.2 / 3389.2 (n=13) |
| lossy | 0.538 | 7 / 13 | 0.291–0.768 | 211.5 / 2423.3 / 2423.3 (n=7) |
| out_of_order | 0.923 | 12 / 13 | 0.667–0.986 | 274.0 / 2007.4 / 2577.5 (n=12) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.046 | 2 / 43 | 0.013–0.155 |
| clock_skew_heavy | 0.037 | 1 / 27 | 0.007–0.183 |
| collector_outage | 0.000 | 0 / 53 | 0.000–0.068 |
| dns_blind | 0.056 | 2 / 36 | 0.015–0.181 |
| dns_late | 0.022 | 1 / 46 | 0.004–0.113 |
| duplicates | 0.053 | 3 / 57 | 0.018–0.144 |
| host_lag | 0.017 | 1 / 59 | 0.003–0.090 |
| key_step_missing | 0.035 | 2 / 58 | 0.009–0.117 |
| late_heavy | 0.000 | 0 / 45 | 0.000–0.079 |
| lossy | 0.023 | 1 / 43 | 0.004–0.121 |
| out_of_order | 0.062 | 3 / 48 | 0.021–0.168 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.897 | 35 / 39 | 0.764–0.959 | 30.1 / 297.7 / 490.4 (n=35) |
| normal | 0.742 | 46 / 62 | 0.621–0.835 | 212.2 / 381.0 / 473.1 (n=46) |
| slow | 0.844 | 27 / 32 | 0.682–0.931 | 811.4 / 1168.9 / 1520.9 (n=27) |
| very_slow | 0.842 | 16 / 19 | 0.624–0.945 | 2709.9 / 3389.2 / 4629.8 (n=16) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.776 | 90 / 116 | 0.692–0.842 | 255.5 / 2472.2 / 3074.7 (n=90) |
| 3 | 0.889 | 16 / 18 | 0.672–0.969 | 221.1 / 1070.4 / 1520.9 (n=16) |
| 4 | 1.000 | 10 / 10 | 0.723–1.000 | 155.0 / 718.5 / 2811.1 (n=10) |
| 5 | 1.000 | 8 / 8 | 0.676–1.000 | 211.5 / 2709.9 / 2709.9 (n=8) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.849 | 56 / 66 | 0.743–0.916 | 274.0 / 1086.5 / 2577.5 (n=56) |
| True | 0.791 | 68 / 86 | 0.693–0.863 | 211.5 / 2857.0 / 3220.3 (n=68) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.000 | 0 / 289 | 0.000–0.013 |
| True | 0.071 | 16 / 226 | 0.044–0.112 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

388767 delivered events in 48.406 s: 124.51 µs per event; per-event p50 0.1 ms; worst single event 122.3737 ms.

| stage | µs per event |
|---|---:|
| incident | 0.31 |
| merge | 3.27 |
| normalise | 35.84 |
| relate | 30.42 |
| rescore | 10.21 |
| score | 38.17 |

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
