# kxeval results: split `dev`, detector `frozen` (aa703148c4c8516d)

Dataset kxeval-3 · generator 3.0.0 · scenario set 81771e247dfda910 · split digest `115e219847ea2b8c` · runs scored: 200

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (102) | TP 67 | FN 35 |
| negative units (336) | FP 41 | TN 295 |

recall 0.657 (95% CI 0.560–0.742) · precision 0.620 · F1 0.638 · FPR 0.122 (95% CI 0.091–0.161) · FDR 0.380

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (102) | TP 65 | FN 37 |
| negative units (336) | FP 41 | TN 295 |

recall 0.637 (95% CI 0.540–0.724) · precision 0.613 · F1 0.625 · FPR 0.122 (95% CI 0.091–0.161) · FDR 0.387

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (102) | TP 28 | FN 74 |
| negative units (336) | FP 209 | TN 127 |

recall 0.275 (95% CI 0.197–0.368) · precision 0.118 · F1 0.165 · FPR 0.622 (95% CI 0.569–0.672) · FDR 0.882

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 200 · TP 59 FN 31 FP 31 TN 79 · recall 0.656 · precision 0.656 · F1 0.656 · FPR 0.282

**Predicted incidents**: 107 total; 65 attributed to a coordinated instance, 42 to a benign/single instance, 0 to background only; incident precision 0.608. True incidents that also absorbed benign/single events: 5.

**Observability**: 95 of 102 positive units had their minimum defining evidence delivered (share 0.931). Recall on observable units 0.684 (65/95); on unobservable units 0.286 (2/7).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 189.6 / 1730.7 / 2461.4 (n=67) |
| chain wait (trigger event − first event, true time) | 140.9 / 1730.3 / 2261.3 (n=62) |
| delivery delay of the trigger event | 1.3 / 73.4 / 174.5 (n=62) |
| excess over minimum defining evidence | 0.0 / 131.6 / 361.1 (n=65) |

Trigger event belongs to the instance in 0.925 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 29.3 / 242.2 / 274.0 (n=27) |
| normal | 273.4 / 429.7 / 473.1 (n=27) |
| slow | 1247.7 / 2129.1 / 2129.1 (n=7) |
| very_slow | 2461.4 / 2907.8 / 2907.8 (n=6) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 134.4 / 1625.5 / 1730.7 (n=22) |
| delayed | 242.2 / 2461.4 / 2907.8 (n=19) |
| missing | 142.5 / 1247.7 / 2129.1 (n=26) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 0.875, agent recall 1.000, first event found 0.851.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| beacon_then_relay | 0.455 | 5 / 11 | 0.213–0.720 | 339.0 / 1551.9 / 1551.9 (n=5) |
| credential_handoff | 0.800 | 12 / 15 | 0.548–0.929 | 253.0 / 680.1 / 1247.7 (n=12) |
| dns_staging | 0.556 | 5 / 9 | 0.267–0.811 | 111.2 / 404.4 / 404.4 (n=5) |
| fanout_exec | 1.000 | 13 / 13 | 0.772–1.000 | 321.7 / 2654.9 / 2907.8 (n=13) |
| lineage_pivot | 0.846 | 11 / 13 | 0.578–0.957 | 57.7 / 231.8 / 242.2 (n=11) |
| partial_chain | 0.056 | 1 / 18 | 0.010–0.258 | 189.6 / 189.6 / 189.6 (n=1) |
| script_drop_exec | 0.909 | 10 / 11 | 0.623–0.984 | 175.6 / 723.0 / 1625.5 (n=10) |
| staged_exfil | 0.833 | 10 / 12 | 0.552–0.953 | 93.9 / 1730.7 / 2129.1 (n=10) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.786 | 11 / 14 | 0.524–0.924 |
| background | 0.000 | 0 / 200 | 0.000–0.019 |
| backup_handoff | 0.182 | 2 / 11 | 0.051–0.477 |
| config_rollout | 0.625 | 10 / 16 | 0.386–0.815 |
| deploy_identity | 0.900 | 9 / 10 | 0.596–0.982 |
| key_rotation | 0.214 | 3 / 14 | 0.076–0.476 |
| shared_dataset | 0.235 | 4 / 17 | 0.096–0.473 |
| solo_exfil | 0.091 | 2 / 22 | 0.025–0.278 |
| solo_privesc | 0.000 | 0 / 17 | 0.000–0.184 |
| status_probe_burst | 0.000 | 0 / 15 | 0.000–0.204 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.710 | 22 / 31 | 0.534–0.839 | 134.4 / 1625.5 / 1730.7 (n=22) |
| delayed | 0.731 | 19 / 26 | 0.539–0.863 | 242.2 / 2461.4 / 2907.8 (n=19) |
| missing | 0.578 | 26 / 45 | 0.433–0.710 | 142.5 / 1247.7 / 2129.1 (n=26) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.111 | 9 / 81 | 0.060–0.198 |
| delayed | 0.130 | 16 / 123 | 0.082–0.201 |
| missing | 0.121 | 16 / 132 | 0.076–0.188 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.688 | 11 / 16 | 0.444–0.858 | 372.4 / 1625.5 / 2476.4 (n=11) |
| collector_outage | 0.385 | 5 / 13 | 0.177–0.645 | 253.0 / 473.1 / 473.1 (n=5) |
| dns_blind | 0.692 | 9 / 13 | 0.424–0.873 | 273.6 / 2129.1 / 2129.1 (n=9) |
| duplicates | 0.733 | 11 / 15 | 0.480–0.891 | 41.1 / 723.0 / 1730.7 (n=11) |
| host_lag | 0.667 | 6 / 9 | 0.354–0.879 | 167.9 / 2262.8 / 2262.8 (n=6) |
| key_step_missing | 0.750 | 3 / 4 | 0.301–0.954 | 142.5 / 273.4 / 273.4 (n=3) |
| late_heavy | 0.556 | 5 / 9 | 0.267–0.811 | 301.2 / 2907.8 / 2907.8 (n=5) |
| lossy | 0.600 | 9 / 15 | 0.357–0.802 | 93.9 / 2654.9 / 2654.9 (n=9) |
| out_of_order | 1.000 | 8 / 8 | 0.676–1.000 | 274.0 / 729.2 / 729.2 (n=8) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.114 | 4 / 35 | 0.045–0.260 |
| collector_outage | 0.103 | 4 / 39 | 0.041–0.236 |
| dns_blind | 0.179 | 5 / 28 | 0.079–0.356 |
| duplicates | 0.109 | 5 / 46 | 0.047–0.230 |
| host_lag | 0.100 | 4 / 40 | 0.040–0.231 |
| key_step_missing | 0.050 | 1 / 20 | 0.009–0.236 |
| late_heavy | 0.128 | 5 / 39 | 0.056–0.267 |
| lossy | 0.133 | 6 / 45 | 0.063–0.262 |
| out_of_order | 0.159 | 7 / 44 | 0.079–0.294 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.818 | 27 / 33 | 0.656–0.914 | 29.3 / 242.2 / 274.0 (n=27) |
| normal | 0.711 | 27 / 38 | 0.552–0.830 | 273.4 / 429.7 / 473.1 (n=27) |
| slow | 0.438 | 7 / 16 | 0.231–0.668 | 1247.7 / 2129.1 / 2129.1 (n=7) |
| very_slow | 0.400 | 6 / 15 | 0.198–0.642 | 2461.4 / 2907.8 / 2907.8 (n=6) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.536 | 37 / 69 | 0.420–0.649 | 167.9 / 429.7 / 1551.9 (n=37) |
| 3 | 0.882 | 15 / 17 | 0.657–0.967 | 274.0 / 2654.9 / 2907.8 (n=15) |
| 4 | 0.889 | 8 / 9 | 0.565–0.980 | 301.2 / 2461.4 / 2461.4 (n=8) |
| 5 | 1.000 | 7 / 7 | 0.646–1.000 | 163.0 / 2476.4 / 2476.4 (n=7) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.654 | 36 / 55 | 0.522–0.766 | 111.2 / 2129.1 / 2476.4 (n=36) |
| True | 0.660 | 31 / 47 | 0.517–0.778 | 274.0 / 1625.5 / 2262.8 (n=31) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.087 | 16 / 183 | 0.054–0.137 |
| True | 0.163 | 25 / 153 | 0.113–0.230 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

237417 delivered events in 25.832 s: 108.81 µs per event; per-event p50 0.1 ms; worst single event 185.1353 ms.

| stage | µs per event |
|---|---:|

## Missed positive units (dev only)

| run | family | timing | condition | observable |
|---|---|---|---|---|
| dev-0016 | dns_staging | slow | clean | True |
| dev-0023 | credential_handoff | very_slow | late_heavy | True |
| dev-0028 | partial_chain | normal | dns_blind | True |
| dev-0028 | partial_chain | very_slow | dns_blind | True |
| dev-0029 | partial_chain | normal | collector_outage | True |
| dev-0034 | dns_staging | normal | collector_outage | True |
| dev-0042 | script_drop_exec | slow | duplicates | True |
| dev-0048 | partial_chain | normal | collector_outage | False |
| dev-0064 | partial_chain | slow | host_lag | True |
| dev-0071 | staged_exfil | very_slow | lossy | True |
| dev-0074 | partial_chain | very_slow | clean | True |
| dev-0084 | lineage_pivot | fast | lossy | True |
| dev-0087 | partial_chain | very_slow | late_heavy | True |
| dev-0088 | partial_chain | normal | duplicates | True |
| dev-0090 | beacon_then_relay | fast | key_step_missing | False |
| dev-0104 | beacon_then_relay | slow | clean | True |
| dev-0113 | dns_staging | normal | clean | True |
| dev-0119 | partial_chain | slow | late_heavy | True |
| dev-0121 | partial_chain | normal | duplicates | True |
| dev-0124 | partial_chain | slow | lossy | True |
| dev-0130 | beacon_then_relay | fast | lossy | False |
| dev-0135 | lineage_pivot | fast | collector_outage | False |
| dev-0145 | partial_chain | normal | collector_outage | True |
| dev-0147 | partial_chain | slow | dns_blind | True |
| dev-0157 | beacon_then_relay | normal | late_heavy | True |
| dev-0161 | beacon_then_relay | very_slow | lossy | True |
| dev-0162 | beacon_then_relay | very_slow | dns_blind | True |
| dev-0163 | partial_chain | very_slow | lossy | True |
| dev-0175 | partial_chain | normal | collector_outage | True |
| dev-0176 | credential_handoff | fast | host_lag | True |
| dev-0182 | dns_staging | slow | collector_outage | True |
| dev-0190 | partial_chain | fast | clean | True |
| dev-0193 | credential_handoff | slow | collector_outage | False |
| dev-0198 | partial_chain | normal | host_lag | True |
| dev-0199 | staged_exfil | very_slow | duplicates | True |

## Flagged negative units (dev only)

| run | family | condition |
|---|---|---|
| dev-0002 | audit_sweep | out_of_order |
| dev-0006 | deploy_identity | out_of_order |
| dev-0011 | key_rotation | out_of_order |
| dev-0013 | deploy_identity | clean |
| dev-0017 | audit_sweep | lossy |
| dev-0018 | deploy_identity | lossy |
| dev-0025 | deploy_identity | collector_outage |
| dev-0025 | config_rollout | collector_outage |
| dev-0027 | audit_sweep | duplicates |
| dev-0029 | deploy_identity | collector_outage |
| dev-0032 | config_rollout | host_lag |
| dev-0037 | audit_sweep | late_heavy |
| dev-0040 | backup_handoff | late_heavy |
| dev-0043 | config_rollout | lossy |
| dev-0044 | config_rollout | out_of_order |
| dev-0050 | solo_exfil | out_of_order |
| dev-0054 | shared_dataset | dns_blind |
| dev-0054 | deploy_identity | dns_blind |
| dev-0063 | deploy_identity | late_heavy |
| dev-0074 | shared_dataset | clean |
| dev-0083 | config_rollout | lossy |
| dev-0086 | audit_sweep | host_lag |
| dev-0091 | key_rotation | out_of_order |
| dev-0100 | shared_dataset | duplicates |
| dev-0123 | config_rollout | host_lag |
| dev-0126 | audit_sweep | duplicates |
| dev-0127 | deploy_identity | dns_blind |
| dev-0137 | audit_sweep | duplicates |
| dev-0138 | config_rollout | out_of_order |
| dev-0142 | audit_sweep | key_step_missing |
| dev-0144 | audit_sweep | lossy |
| dev-0146 | audit_sweep | duplicates |
| dev-0152 | config_rollout | late_heavy |
| dev-0162 | config_rollout | dns_blind |
| dev-0164 | key_rotation | late_heavy |
| dev-0165 | config_rollout | collector_outage |
| dev-0168 | solo_exfil | clean |
| dev-0173 | deploy_identity | lossy |
| dev-0174 | backup_handoff | host_lag |
| dev-0183 | audit_sweep | clean |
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
