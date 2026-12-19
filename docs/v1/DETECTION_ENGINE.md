# Detection engine (v1)

Code: `backend/kausalyx/{policy,anomaly,correlation,pipeline}.py`. Configuration: `EngineConfig` in `correlation.py`, editable by an admin under Configuration (stored in the database, applied by rebuilding the engine).

The engine answers one question per cluster of related events: **is this one agent's activity, related activity, a policy violation, or a suspected chain across agents?** It never answers "is this an attack".

## 1. Per-event scoring

| Signal | Source | Meaning |
|---|---|---|
| Policy findings | `policy.py` | `policy_violation` (observed action contradicts a deny policy), `sandbox_boundary` (outside the sandbox's allowed paths, egress or tools), `integrity` (invalid signature), `telemetry_gap`, `collector_silent`. Observed facts. |
| Anomaly percentile | `anomaly.py` | Per-role bigram model over tokens `category:event_type:resource_class`, calibrated to a percentile on held-out normal data. An event is **notable** at or above the 0.995 percentile, or with a finding. |
| Rarity | baseline | How few roles normally touch this resource (and, in v1, this DNS name or address: the endpoint baseline). |
| Stage | `policy.py` | discovery, collection, privilege, staging, execution, egress. |
| Single-event severity | derived | What a one-event-at-a-time monitor would alert on. Kept for comparison; it does not drive the ladder. |

## 2. Relationships

Ten rules link two events, each with a base weight, a decay over the time between them, an evidence class and an explanation. They are listed with their parameters in [CORRELATION_RULES.md](CORRELATION_RULES.md). Rules that rest on an identical value (same file written then read, same permission target, same credential, parent and child process, an unseen address passed from one agent to another through DNS) are **identity links**.

Direction and time (v1):

- Every edge points forward in event time. Symmetric rules order strictly by timestamp.
- Directional rules may cross a small negative gap only within the clock skew between the two hosts (30 s between hosts, 1 s on one host). Such edges are marked `order_uncertain` and decay on the absolute gap; they no longer get full strength.
- A late event (arriving after later events from other agents) is related in both directions: back to earlier events, and forward to events already seen (a late DNS answer is reconciled with the connection it explains; a late notable event links forward to its agent's next step).

## 3. Clusters

Edges at or above `min_edge` (0.20) merge their events' clusters (union-find). For each cluster:

- **Evidence** is a noisy-OR over edges, with repeated observations grouped (v1): co-access rules (`shared_resource`, `shared_endpoint`, `colocated_novel_activity`, `sequence_similarity`, `dns_resolution`) count once per rule and pair of agents, at their strongest; same-agent edges count at half weight, grouped per agent. Ten reads of the same config file by the same two agents are one relationship, not ten.
- **Progression** is the longest run of attack stages in time order over evidential events (events that carry a cross-agent link or a finding).
- **Single-agent progression** is the longest run any one agent shows alone.
- **Impact** is an observed consequence: a policy finding, egress to a destination unusual for the role, a touch of a sensitive path, a broad permission grant, a process started across a sandbox boundary, or a credential with established owners turning up in another role.
- **Score** combines evidence, progression and impact.

## 4. Escalation ladder

| Level | Raised when |
|---|---|
| isolated anomaly | one notable event, nothing related |
| related activity | two or more events linked, or score ≥ 0.35 |
| confirmed policy violation | a policy finding, without a cross-agent chain |
| **suspected coordinated incident** | (a) two or more agents, at least 3 ordered stages, score ≥ 0.60, an impact, **and** the cross-agent part adds a stage beyond what one agent shows alone, unless an identity link joins the agents or two agents reached the same unusual destination; or (b) the partial-chain path: an identity link between agents, then a further impact by the receiving agent, at least 2 stages and score ≥ 0.35 |
| confirmed security incident | **only** by an admin, with a written verification note |

The software never reaches "confirmed". A cluster without an impact stays "related activity" with a note that it fits a planned operation such as a configuration rollout.

v1 rules added to cut false positives, with the reason:

- **Solo progression** (audit D8): one agent's full progression plus other agents that merely touched the same files is that agent's activity. 
- **Grouped evidence** (audit D7): repeated co-access no longer saturates evidence.
- **Tool boundary note** (audit Q3): running a tool outside the sandbox allow-list is a boundary note, not an impact, for the partial-chain path. Readers of a shared dataset that then run an unlisted training tool are not a hand-off chain.

## 5. Chain status

Each suspected incident also carries a chain status that says how much of the chain is observed:

| Chain status | Meaning |
|---|---|
| confirmed_observed | 2+ agents, 3+ ordered stages, joined by at least one observed identity link |
| partially_observed | 2+ agents joined by an observed identity link, fewer stages |
| inferred | agents joined only by statistical links |
| unverified_hypothesis | no cross-agent link |

"confirmed_observed" means the links are observed, not that the incident is confirmed.

## 6. Incomplete telemetry

- A sequence gap from a collector becomes a `telemetry_gap` event; incidents involving that collector say events may be missing, not absent.
- A collector that stops sending heartbeats is reported silent by the watchdog.
- Each incident gets a completeness rating (complete, partial, degraded) with reasons: gaps, late arrivals, unsigned or invalid events, missing stages, and what the involved collectors cannot observe (for example hostwatch cannot see DNS). See [INCIDENT_RECONSTRUCTION.md](INCIDENT_RECONSTRUCTION.md).

## 7. Settings

| Setting | Default | Effect |
|---|---|---|
| window_s | 900 | look-back for statistical rules |
| tau_s | 600 | decay constant for statistical rules |
| handoff_tau_s | 1800 | decay for staged files |
| identity_window_s / identity_tau_s | 14400 / 3600 | look-back and decay for identity links |
| notable_anomaly | 0.995 | anomaly percentile for a notable event |
| min_edge | 0.20 | weakest edge kept |
| skew_s / same_host_skew_s | 30 / 1 | clock tolerance between hosts / on one host |
| suspect_score / related_score | 0.60 / 0.35 | ladder thresholds |
| min_progression | 3 | ordered stages for a full chain |
| late_tolerance_s | 1800 | how late an event may arrive and still be related through time-window rules |

None of these were tuned on the held-out test split. The v1 values are the v0.2 values; v1 changed rules, not thresholds.

## 8. Known weaknesses

From the held-out run ([BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md)): build-and-test pipelines between two agents look like script drops (ci_artifact_relay flagged 26/29); DNS chains through shared infrastructure (3/26) and DNS-only exfiltration (8/22) are mostly missed; a chain whose linking step is never delivered is usually missed (11/28). A weak edge can still pull a large unrelated cluster in (audit D9, not addressed in v1).
