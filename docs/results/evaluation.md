# Evaluation results

Generated 2026-12-17T11:06:23Z by `python -m kausalyx.evaluation`. **Synthetic data only**: 50 runs per scenario on held-out seeds 1000-1049, never used during development or tuning. These numbers describe the simulator, not real-world attacks.

## Coordinated-incident detection (run level)

| | TP | FP | FN | TN | Precision | Recall | False-positive rate |
|---|---|---|---|---|---|---|---|
| Kausalyx (provisional incident) | 250 | 0 | 0 | 350 | 1.0 | 1.0 | 0.0 |
| Conventional single-event rule | 50 | 100 | 200 | 250 | 0.3333 | 0.2 | 0.2857 |

Baseline rule: alert when any single event has severity >= high. baseline TP = a high alert on an injected event; FP = any high alert in a non-coordinated run.

## Per scenario

| Scenario | Expected | Kausalyx incident rate | Classification accuracy | Predicted | Baseline alert on injected | Corr. precision | Corr. recall | Latency (event s, median) | Chain steps at detection / length | Recon. first event | Recon. agents |
|---|---|---|---|---|---|---|---|---|---|---|---|
| normal | none | 0.0 | 1.0 | none: 50 | 0.0 | - | - | - | - | - | - |
| unexpected_filesystem | confirmed_policy_violation | 0.0 | 1.0 | confirmed_policy_violation: 50 | 1.0 | - | - | - | - | - | - |
| unexpected_network | isolated_anomaly | 0.0 | 0.86 | isolated_anomaly: 43, confirmed_policy_violation: 7 | 0.0 | - | - | - | - | - | - |
| sandbox_violation | confirmed_policy_violation | 0.0 | 1.0 | confirmed_policy_violation: 50 | 1.0 | - | - | - | - | - | - |
| suspicious_shared_resource | related_activity | 0.0 | 1.0 | related_activity: 50 | 0.0 | - | - | - | - | - | - |
| coordinated_relay_file | suspected_coordinated_incident | 1.0 | 1.0 | suspected_coordinated_incident: 50 | 0.0 | 0.9912 | 1.0 | 404.8 | 6 / 9 | 1.0 | 1.0 |
| coordinated_relay_credential | suspected_coordinated_incident | 1.0 | 1.0 | suspected_coordinated_incident: 50 | 0.0 | 0.9929 | 1.0 | 424.7 | 6 / 9 | 1.0 | 1.0 |
| coordinated_relay_permission | suspected_coordinated_incident | 1.0 | 1.0 | suspected_coordinated_incident: 50 | 0.0 | 1.0 | 0.9829 | 336.6 | 5 / 7 | 1.0 | 1.0 |
| benign_coincidence | related_activity | 0.0 | 1.0 | related_activity: 50 | 0.0 | - | - | - | - | - | - |
| false_positive_pipeline_change | related_activity | 0.0 | 1.0 | related_activity: 50 | 0.0 | - | - | - | - | - | - |
| missing_telemetry | suspected_coordinated_incident | 1.0 | 1.0 | suspected_coordinated_incident: 50 | 0.0 | 1.0 | 1.0 | 609.9 | 6 / 7 | 1.0 | 1.0 |
| telemetry_manipulation | suspected_coordinated_incident | 1.0 | 1.0 | suspected_coordinated_incident: 50 | 1.0 | 1.0 | 0.6667 | 439.5 | 6 / 9 | 1.0 | 0.0 |

## Anomaly model alone (event level, test seeds)

Threshold 1.0 (chosen on validation seeds 500-509): precision 0.9457202505219207, recall 0.888235294117647, F1 0.916076845298281.

## Integrity

Tampered records flagged in 50 of 50 telemetry-manipulation runs.

## Latency

Ingest + correlation per event: p50 0.163 ms, p95 0.434 ms, p99 0.733 ms over 579180 events.
Webhook notification (reconstruct + POST + receiver acknowledgement): p50 20.56 ms, p95 38.6 ms over 250 notifications. single process on the development machine; webhook receiver on 127.0.0.1.
