# kxeval results: split `val`, detector `frozen` (aa703148c4c8516d)

Dataset kxeval-3 · generator 3.0.0 · scenario set 81771e247dfda910 · split digest `e54a63650eb58ce9` · runs scored: 200

All telemetry is synthetic. These figures describe behaviour on this generator, not real-world efficacy.

## Headline (unit level)

**Kausalyx, units (positive = coordinated instance)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (104) | TP 67 | FN 37 |
| negative units (327) | FP 32 | TN 295 |

recall 0.644 (95% CI 0.549–0.730) · precision 0.677 · F1 0.660 · FPR 0.098 (95% CI 0.070–0.135) · FDR 0.323

**Kausalyx, strict match (incident covers 2+ of the chain's agents)**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (104) | TP 64 | FN 40 |
| negative units (327) | FP 32 | TN 295 |

recall 0.615 (95% CI 0.519–0.703) · precision 0.667 · F1 0.640 · FPR 0.098 (95% CI 0.070–0.135) · FDR 0.333

**Single-event baseline (any HIGH event), units**

| | predicted incident | no incident |
|---|---:|---:|
| positive units (104) | TP 26 | FN 78 |
| negative units (327) | FP 204 | TN 123 |

recall 0.250 (95% CI 0.177–0.341) · precision 0.113 · F1 0.156 · FPR 0.624 (95% CI 0.570–0.675) · FDR 0.887

**Run level (v2-compatible: positive run = contains a coordinated instance; FP = negative run with any incident)**

runs 200 · TP 57 FN 33 FP 20 TN 90 · recall 0.633 · precision 0.740 · F1 0.683 · FPR 0.182

**Predicted incidents**: 94 total; 62 attributed to a coordinated instance, 32 to a benign/single instance, 0 to background only; incident precision 0.660. True incidents that also absorbed benign/single events: 4.

**Observability**: 94 of 104 positive units had their minimum defining evidence delivered (share 0.904). Recall on observable units 0.681 (64/94); on unobservable units 0.300 (3/10).

## Latency (detected positive units; seconds; median / p90 / p95)

| measure | median / p90 / p95 |
|---|---|
| total latency (raised − first event) | 147.5 / 809.8 / 869.0 (n=67) |
| chain wait (trigger event − first event, true time) | 113.6 / 462.4 / 867.7 (n=58) |
| delivery delay of the trigger event | 1.3 / 200.8 / 289.9 (n=58) |
| excess over minimum defining evidence | 0.0 / 15.7 / 92.5 (n=64) |

Trigger event belongs to the instance in 0.866 of detections.

| timing profile | latency median / p90 / p95 |
|---|---|
| fast | 47.5 / 153.8 / 222.5 (n=23) |
| normal | 196.8 / 464.3 / 849.5 (n=36) |
| slow | 809.8 / 1282.7 / 1282.7 (n=6) |
| very_slow | -180.5 / 1128.3 / 1128.3 (n=2) |

| condition group | latency median / p90 / p95 |
|---|---|
| complete | 147.5 / 620.8 / 1230.6 (n=13) |
| delayed | 222.5 / 808.6 / 849.5 (n=30) |
| missing | 60.1 / 869.0 / 1128.3 (n=24) |

**Reconstruction** (detected units, medians): event recall 1.000, event precision 0.727, agent recall 1.000, first event found 0.940.

## Positives by family

| family | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| beacon_then_relay | 0.556 | 5 / 9 | 0.267–0.811 | 416.0 / 1282.7 / 1282.7 (n=5) |
| credential_handoff | 0.600 | 9 / 15 | 0.357–0.802 | 147.5 / 1230.6 / 1230.6 (n=9) |
| dns_staging | 0.632 | 12 / 19 | 0.410–0.808 | 193.5 / 387.5 / 849.5 (n=12) |
| fanout_exec | 0.833 | 10 / 12 | 0.552–0.953 | 137.4 / 246.8 / 620.8 (n=10) |
| lineage_pivot | 0.923 | 12 / 13 | 0.667–0.986 | 49.3 / 65.7 / 153.8 (n=12) |
| partial_chain | 0.429 | 6 / 14 | 0.214–0.674 | 307.1 / 1128.3 / 1128.3 (n=6) |
| script_drop_exec | 0.750 | 6 / 8 | 0.409–0.928 | 128.1 / 374.4 / 374.4 (n=6) |
| staged_exfil | 0.500 | 7 / 14 | 0.268–0.732 | 308.2 / 595.4 / 595.4 (n=7) |

## Negatives by family

| family | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| audit_sweep | 0.688 | 11 / 16 | 0.444–0.858 |
| background | 0.000 | 0 / 200 | 0.000–0.019 |
| backup_handoff | 0.273 | 3 / 11 | 0.098–0.566 |
| config_rollout | 0.625 | 5 / 8 | 0.306–0.863 |
| deploy_identity | 1.000 | 6 / 6 | 0.610–1.000 |
| key_rotation | 0.000 | 0 / 13 | 0.000–0.228 |
| shared_dataset | 0.263 | 5 / 19 | 0.118–0.488 |
| solo_exfil | 0.062 | 1 / 16 | 0.011–0.283 |
| solo_privesc | 0.053 | 1 / 19 | 0.009–0.246 |
| status_probe_burst | 0.000 | 0 / 19 | 0.000–0.168 |

## Positives by condition group

| condition group | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| complete | 0.684 | 13 / 19 | 0.460–0.846 | 147.5 / 620.8 / 1230.6 (n=13) |
| delayed | 0.769 | 30 / 39 | 0.617–0.874 | 222.5 / 808.6 / 849.5 (n=30) |
| missing | 0.522 | 24 / 46 | 0.381–0.659 | 60.1 / 869.0 / 1128.3 (n=24) |

## Negatives by condition group

| condition group | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| complete | 0.130 | 10 / 77 | 0.072–0.223 |
| delayed | 0.115 | 13 / 113 | 0.069–0.187 |
| missing | 0.066 | 9 / 137 | 0.035–0.120 |

## Positives by condition

| condition | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| clean | 0.667 | 8 / 12 | 0.391–0.862 | 147.5 / 1230.6 / 1230.6 (n=8) |
| collector_outage | 0.583 | 7 / 12 | 0.320–0.807 | 146.1 / 1282.7 / 1282.7 (n=7) |
| dns_blind | 0.667 | 6 / 9 | 0.354–0.879 | 26.9 / 115.0 / 115.0 (n=6) |
| duplicates | 0.714 | 5 / 7 | 0.359–0.918 | 50.6 / 464.3 / 464.3 (n=5) |
| host_lag | 0.917 | 11 / 12 | 0.646–0.985 | 196.8 / 387.5 / 416.0 (n=11) |
| key_step_missing | 0.455 | 5 / 11 | 0.213–0.720 | 60.1 / 325.9 / 325.9 (n=5) |
| late_heavy | 0.692 | 9 / 13 | 0.424–0.873 | 312.1 / 860.4 / 860.4 (n=9) |
| lossy | 0.429 | 6 / 14 | 0.214–0.674 | 137.4 / 1128.3 / 1128.3 (n=6) |
| out_of_order | 0.714 | 10 / 14 | 0.454–0.883 | 246.8 / 595.4 / 809.8 (n=10) |

## Negatives by condition

| condition | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| clean | 0.091 | 4 / 44 | 0.036–0.212 |
| collector_outage | 0.073 | 3 / 41 | 0.025–0.194 |
| dns_blind | 0.061 | 2 / 33 | 0.017–0.196 |
| duplicates | 0.182 | 6 / 33 | 0.086–0.344 |
| host_lag | 0.000 | 0 / 28 | 0.000–0.121 |
| key_step_missing | 0.088 | 3 / 34 | 0.030–0.230 |
| late_heavy | 0.163 | 7 / 43 | 0.081–0.300 |
| lossy | 0.035 | 1 / 29 | 0.006–0.172 |
| out_of_order | 0.143 | 6 / 42 | 0.067–0.278 |

## Positives by timing

| timing | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| fast | 0.742 | 23 / 31 | 0.568–0.863 | 47.5 / 153.8 / 222.5 (n=23) |
| normal | 0.766 | 36 / 47 | 0.628–0.864 | 196.8 / 464.3 / 849.5 (n=36) |
| slow | 0.462 | 6 / 13 | 0.232–0.709 | 809.8 / 1282.7 / 1282.7 (n=6) |
| very_slow | 0.154 | 2 / 13 | 0.043–0.422 | -180.5 / 1128.3 / 1128.3 (n=2) |

## Positives by n_agents

| n_agents | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| 2 | 0.620 | 44 / 71 | 0.503–0.724 | 147.5 / 808.6 / 860.4 (n=44) |
| 3 | 0.632 | 12 / 19 | 0.410–0.808 | 308.2 / 869.0 / 1230.6 (n=12) |
| 4 | 0.769 | 10 / 13 | 0.497–0.918 | 108.6 / 246.8 / 464.3 (n=10) |
| 5 | 1.000 | 1 / 1 | 0.206–1.000 | 24.0 / 24.0 / 24.0 (n=1) |

## Positives by multi-instance run

| multi-instance run | recall | detected / positives | 95% CI | latency median / p90 / p95 |
|---|---:|---:|---|---|
| False | 0.569 | 29 / 51 | 0.433–0.695 | 186.8 / 809.8 / 849.5 (n=29) |
| True | 0.717 | 38 / 53 | 0.584–0.820 | 115.0 / 860.4 / 1230.6 (n=38) |

## Negatives by multi-instance run

| multi-instance run | FPR | flagged / negatives | 95% CI |
|---|---:|---:|---|
| False | 0.053 | 10 / 190 | 0.029–0.094 |
| True | 0.161 | 22 / 137 | 0.108–0.231 |

## Processing cost (wall clock, this machine; not reproducible bit-for-bit)

241051 delivered events in 26.019 s: 107.94 µs per event; per-event p50 0.1 ms; worst single event 196.4891 ms.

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
