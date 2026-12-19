# kxeval results: split `dev`, detector `current` (2da3b0ae88f69320)

Dataset kxeval-3 · generator 3.0.0 · scenario set 81771e247dfda910 · split digest `115e219847ea2b8c` · runs scored: 200

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (102) | TP 91 | FN 11 |
| negative units (336) | FP 32 | TN 304 |

recall 0.892 (95% CI 0.817–0.939) · precision 0.740 · F1 0.809 · FPR 0.095 (95% CI 0.068–0.131) · FDR 0.260

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (102) | TP 90 | FN 12 |
| negative units (336) | FP 32 | TN 304 |

recall 0.882 (95% CI 0.805–0.931) · precision 0.738 · F1 0.804 · FPR 0.095 (95% CI 0.068–0.131) · FDR 0.262

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (102) | TP 28 | FN 74 |
| negative units (336) | FP 209 | TN 127 |

recall 0.275 (95% CI 0.197–0.368) · precision 0.118 · F1 0.165 · FPR 0.622 (95% CI 0.569–0.672) · FDR 0.882

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 200 · TP 80 FN 10 FP 22 TN 88 · recall 0.889 · precision 0.784 · F1 0.833 · FPR 0.200

**Predicted incidents**: 121 total; 89 attributed to a coordinated instance, 32 to a benign/single instance, 0 to background only; incident precision 0.736. True incidents that also absorbed benign/single events: 5.

**Observability**: 95 of 102 positive units had their minimum defining evidence delivered (share 0.931). Recall on observable units 0.937 (89/95); on unobservable units 0.286 (2/7).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 236.8 / 2337.0 / 2751.7 (n=91) |
| chain wait (trigger event − first event, true time) | 217.2 / 2336.3 / 2750.0 (n=89) |
| delivery delay of the trigger event | 1.3 / 89.1 / 174.1 (n=89) |
| excess over minimum defining evidence | 0.0 / 15.0 / 18.4 (n=89) |

Trigger event belongs to the instance in 0.978 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 20.1 / 231.8 / 274.0 (n=30) |
| normal | 225.9 / 339.0 / 404.4 (n=34) |
| slow | 723.0 / 1807.1 / 2337.0 (n=13) |
| very_slow | 2461.4 / 5118.3 / 6761.3 (n=14) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 168.6 / 2315.6 / 2337.0 (n=29) |
| delayed | 274.0 / 2552.3 / 2751.7 (n=25) |
| missing | 253.0 / 2419.9 / 3642.3 (n=37) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 1.000, agent recall 1.000, first event found 0.923.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| beacon_then_relay | 0.727 | 8 / 11 | 0.434–0.902 | 429.7 / 5118.3 / 5118.3 (n=8) |
| credential_handoff | 0.933 | 14 / 15 | 0.702–0.988 | 222.9 / 1807.1 / 2751.7 (n=14) |
| dns_staging | 0.556 | 5 / 9 | 0.267–0.811 | 273.4 / 404.4 / 404.4 (n=5) |
| fanout_exec | 1.000 | 13 / 13 | 0.772–1.000 | 301.2 / 2461.4 / 2552.3 (n=13) |
| lineage_pivot | 0.923 | 12 / 13 | 0.667–0.986 | 55.3 / 231.8 / 236.8 (n=12) |
| partial_chain | 0.889 | 16 / 18 | 0.672–0.969 | 302.2 / 2315.6 / 2805.9 (n=16) |
| script_drop_exec | 1.000 | 11 / 11 | 0.741–1.000 | 215.5 / 1009.4 / 1625.5 (n=11) |
| staged_exfil | 1.000 | 12 / 12 | 0.757–1.000 | 262.7 / 2545.8 / 6761.3 (n=12) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.786 | 11 / 14 | 0.524–0.924 |
| background | 0.000 | 0 / 200 | 0.000–0.019 |
| backup_handoff | 0.000 | 0 / 11 | 0.000–0.259 |
| config_rollout | 0.125 | 2 / 16 | 0.035–0.360 |
| deploy_identity | 0.100 | 1 / 10 | 0.018–0.404 |
| key_rotation | 0.000 | 0 / 14 | 0.000–0.215 |
| shared_dataset | 0.882 | 15 / 17 | 0.657–0.967 |
| solo_exfil | 0.091 | 2 / 22 | 0.025–0.278 |
| solo_privesc | 0.000 | 0 / 17 | 0.000–0.184 |
| status_probe_burst | 0.067 | 1 / 15 | 0.012–0.298 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.935 | 29 / 31 | 0.793–0.982 | 168.6 / 2315.6 / 2337.0 (n=29) |
| delayed | 0.962 | 25 / 26 | 0.811–0.993 | 274.0 / 2552.3 / 2751.7 (n=25) |
| missing | 0.822 | 37 / 45 | 0.687–0.907 | 253.0 / 2419.9 / 3642.3 (n=37) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.123 | 10 / 81 | 0.069–0.213 |
| delayed | 0.098 | 12 / 123 | 0.057–0.163 |
| missing | 0.076 | 10 / 132 | 0.042–0.134 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.875 | 14 / 16 | 0.640–0.965 | 215.5 / 2315.6 / 2337.0 (n=14) |
| collector_outage | 0.615 | 8 / 13 | 0.355–0.823 | 225.9 / 339.0 / 339.0 (n=8) |
| dns_blind | 1.000 | 13 / 13 | 0.772–1.000 | 429.7 / 1880.8 / 5118.3 (n=13) |
| duplicates | 1.000 | 15 / 15 | 0.796–1.000 | 109.5 / 1059.0 / 6761.3 (n=15) |
| host_lag | 1.000 | 9 / 9 | 0.701–1.000 | 143.1 / 1617.4 / 1617.4 (n=9) |
| key_step_missing | 0.750 | 3 / 4 | 0.301–0.954 | 142.5 / 273.4 / 273.4 (n=3) |
| late_heavy | 0.889 | 8 / 9 | 0.565–0.980 | 1050.7 / 2805.9 / 2805.9 (n=8) |
| lossy | 0.867 | 13 / 15 | 0.621–0.963 | 189.6 / 2545.8 / 3642.3 (n=13) |
| out_of_order | 1.000 | 8 / 8 | 0.676–1.000 | 231.8 / 343.3 / 343.3 (n=8) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.114 | 4 / 35 | 0.045–0.260 |
| collector_outage | 0.051 | 2 / 39 | 0.014–0.169 |
| dns_blind | 0.071 | 2 / 28 | 0.020–0.227 |
| duplicates | 0.130 | 6 / 46 | 0.061–0.257 |
| host_lag | 0.075 | 3 / 40 | 0.026–0.199 |
| key_step_missing | 0.050 | 1 / 20 | 0.009–0.236 |
| late_heavy | 0.128 | 5 / 39 | 0.056–0.267 |
| lossy | 0.111 | 5 / 45 | 0.048–0.235 |
| out_of_order | 0.091 | 4 / 44 | 0.036–0.212 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.909 | 30 / 33 | 0.764–0.969 | 20.1 / 231.8 / 274.0 (n=30) |
| normal | 0.895 | 34 / 38 | 0.759–0.958 | 225.9 / 339.0 / 404.4 (n=34) |
| slow | 0.812 | 13 / 16 | 0.570–0.934 | 723.0 / 1807.1 / 2337.0 (n=13) |
| very_slow | 0.933 | 14 / 15 | 0.702–0.988 | 2461.4 / 5118.3 / 6761.3 (n=14) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.855 | 59 / 69 | 0.753–0.919 | 218.2 / 2315.6 / 2805.9 (n=59) |
| 3 | 0.941 | 16 / 17 | 0.730–0.990 | 273.6 / 2552.3 / 2751.7 (n=16) |
| 4 | 1.000 | 9 / 9 | 0.701–1.000 | 301.2 / 6761.3 / 6761.3 (n=9) |
| 5 | 1.000 | 7 / 7 | 0.646–1.000 | 163.0 / 1617.4 / 1617.4 (n=7) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.855 | 47 / 55 | 0.738–0.924 | 168.6 / 2552.3 / 2805.9 (n=47) |
| True | 0.936 | 44 / 47 | 0.828–0.978 | 295.1 / 2315.6 / 2419.9 (n=44) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.044 | 8 / 183 | 0.022–0.084 |
| True | 0.157 | 24 / 153 | 0.108–0.223 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

237417 delivered events in 33.157 s: 139.66 µs per event; per-event p50 0.1 ms; worst single event 172.3795 ms.

| stage | µs per event |
|---|---:|
| incident | 0.36 |
| merge | 3.51 |
| normalise | 45.44 |
| relate | 25.49 |
| rescore | 10.65 |
| score | 46.74 |

## Missed positive units (dev only)

| run | family | timing | condition | observable |
|---|---|---|---|---|
| dev-0016 | dns_staging | slow | clean | True |
| dev-0034 | dns_staging | normal | collector_outage | True |
| dev-0048 | partial_chain | normal | collector_outage | False |
| dev-0090 | beacon_then_relay | fast | key_step_missing | False |
| dev-0113 | dns_staging | normal | clean | True |
| dev-0130 | beacon_then_relay | fast | lossy | False |
| dev-0135 | lineage_pivot | fast | collector_outage | False |
| dev-0157 | beacon_then_relay | normal | late_heavy | True |
| dev-0163 | partial_chain | very_slow | lossy | True |
| dev-0182 | dns_staging | slow | collector_outage | True |
| dev-0193 | credential_handoff | slow | collector_outage | False |

## Flagged negative units (dev only)

| run | family | condition |
|---|---|---|
| dev-0002 | shared_dataset | out_of_order |
| dev-0002 | audit_sweep | out_of_order |
| dev-0014 | status_probe_burst | late_heavy |
| dev-0017 | audit_sweep | lossy |
| dev-0027 | audit_sweep | duplicates |
| dev-0037 | audit_sweep | late_heavy |
| dev-0046 | shared_dataset | late_heavy |
| dev-0050 | solo_exfil | out_of_order |
| dev-0054 | shared_dataset | dns_blind |
| dev-0063 | deploy_identity | late_heavy |
| dev-0074 | shared_dataset | clean |
| dev-0083 | config_rollout | lossy |
| dev-0086 | audit_sweep | host_lag |
| dev-0086 | shared_dataset | host_lag |
| dev-0100 | shared_dataset | duplicates |
| dev-0106 | shared_dataset | collector_outage |
| dev-0126 | audit_sweep | duplicates |
| dev-0132 | shared_dataset | lossy |
| dev-0137 | audit_sweep | duplicates |
| dev-0142 | audit_sweep | key_step_missing |
| dev-0144 | audit_sweep | lossy |
| dev-0146 | audit_sweep | duplicates |
| dev-0152 | config_rollout | late_heavy |
| dev-0159 | shared_dataset | host_lag |
| dev-0163 | shared_dataset | lossy |
| dev-0168 | solo_exfil | clean |
| dev-0171 | shared_dataset | collector_outage |
| dev-0172 | shared_dataset | out_of_order |
| dev-0183 | audit_sweep | clean |
| dev-0187 | shared_dataset | duplicates |
| dev-0190 | shared_dataset | clean |
| dev-0195 | shared_dataset | dns_blind |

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
