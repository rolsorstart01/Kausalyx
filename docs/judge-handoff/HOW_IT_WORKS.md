# How Kausalyx works

## Problem and workflow

A single agent action may be ordinary while several related actions together deserve investigation. Kausalyx accepts structured events, checks and normalizes them, then correlates relationships across agents, resources and time. The application builds an incident graph and timeline, with evidence references, uncertainty and a completeness assessment for human review. A suspected incident is not proof of an attack or intent.

1. **Collect:** `hostwatch` observes processes, connections and selected files outside the agent processes. Polling has gaps and does not observe DNS; the collector reports its capabilities and delivery health.
2. **Protect and store:** secure mode requires a JWT secret and enforces collector signature checks for live telemetry. Demo data and live data are kept in separate stores.
3. **Correlate:** deterministic rules and an anomaly baseline identify and score relationships; duplicates, late data and timing uncertainty are handled explicitly.
4. **Investigate:** a graph, timeline, explanation, reports and lifecycle help a person trace supporting events. Statements distinguish observed, correlated, inferred, suspected and unverified information.
5. **Respond cautiously:** the optional AI analyst is advisory and validated; it is not autonomous response. Isolation requires an explicitly configured adapter and a second authorized approver. The default adapter does not isolate real workloads.

## Boundaries

This is a single-process SQLite candidate, not a proven production security control. The poller can miss short-lived activity and file reads; DNS is not collected. Expected cross-agent pipelines can trigger false positives; one weak link can merge unrelated clusters. There is no token revocation and no automated frontend end-to-end suite. A collector running with a non-elevated token on one workstation does not establish support across all Windows environments or a separate standard-user account. No real-world detection efficacy has been established.

See [architecture](../v1/ARCHITECTURE.md), [security model](../v1/SECURITY_MODEL.md), [collector](../v1/COLLECTOR.md), [detection engine](../v1/DETECTION_ENGINE.md), and [known limitations](../v1/KNOWN_LIMITATIONS.md).
