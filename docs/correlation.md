# Correlation algorithm

> For v1 see [v1/CORRELATION_RULES.md](v1/CORRELATION_RULES.md). This page describes v0.x and is kept for the record.

Source: `backend/kausalyx/correlation.py`. The engine never scores an event on its own. It asks one question: *which earlier events, on other agents, is this event related to, and how strongly?*

## 1. Notable events

An event is **notable** if its anomaly percentile is at least `notable_anomaly` (default 0.995) or it triggered a deterministic finding. Most relationship rules need at least one notable end. Routine shared activity between agents therefore does not form chains.

## 2. Relationship rules

All rules look back over a sliding window (`window_s`, default 900 s) through indices keyed by resource, credential, resolved IP, PID and agent. Strength = base × exp(−Δt / τ).

| Rule | Basis | Base strength | Fires when |
|---|---|---|---|
| `data_handoff` | observed | 0.85 × (0.25 + 0.75 × rarity) | agent A wrote an object and agent B later read the same object |
| `permission_enables` | observed | 0.80 | A changed permissions on an object that B then used |
| `shared_endpoint` | observed | 0.55 × (0.3 + 0.7 × rarity) | two agents contacted the same endpoint |
| `shared_resource` | observed | 0.50 × rarity | two agents accessed a rarely shared object |
| `colocated_novel_activity` | inferred | 0.45 × rarity | two agents touched *different* objects in a location neither role uses in the baseline |
| `credential_reuse` | observed | 0.85 | the same credential id was used by two agents |
| `dns_resolution` | observed | 0.60 (0.45 same agent) | a DNS answer was followed by a connection to that IP |
| `process_lineage` | observed | 0.90 | a process is a child of a PID from another sandbox or agent |
| `followed` | observed | 0.50 | the next notable step by the same agent |
| `sequence_similarity` | inferred | 0.45 × Jaccard | an agent repeats another agent's recent action bigrams (Jaccard ≥ 0.5) |

*Observed* means the two events share an identical identifier in telemetry. *Inferred* means the link is temporal or statistical. The UI draws inferred links dashed, and the reconstruction labels them as such.

**Rarity** comes from the behavioural baseline: how many roles normally touch that resource. A handoff between roles that routinely exchange a family of files is weak evidence. Touching something no role normally shares is strong evidence. Relationships weaker than `min_edge` (0.20) are dropped.

## 3. Clustering

Related events are merged with union-find. A cluster keeps its relationships as edges.

## 4. Scoring

```
evidence    = 1 − Π(1 − s_i)        noisy-OR over edge strengths; same-agent edges count half
progression = min(1, (LIS(stages) − 1) / 3)
breadth     = min(1, (agents − 1) / 2)
anomaly     = mean of the top-5 member anomaly percentiles
score       = 0.45·evidence + 0.25·progression + 0.15·breadth + 0.15·anomaly
```

Stages are discovery → collection → privilege → staging → execution → egress. `LIS` is the length of the longest strictly increasing run of stage indices in time order, so a chain that moves forward through stages counts and a shuffle does not.

## 5. Classification (escalation ladder)

| Class | Condition |
|---|---|
| suspected coordinated incident | ≥ 2 agents, stage progression ≥ 3, score ≥ 0.60 |
| confirmed policy violation | a deterministic `policy_violation` or `sandbox_boundary` finding (observed fact) |
| related activity | ≥ 2 events and (score ≥ 0.35 or any edge) |
| isolated anomaly | otherwise |
| confirmed security incident | **set by an admin only**; never overwritten by the engine |

Severity for a suspected incident is critical when score ≥ 0.80, at least 4 stages are in order and egress is present. It is high when score ≥ 0.70 or egress is present, and medium otherwise.

## What a relationship's confidence means

Every relationship carries `evidence_refs` (the two event ids it links), the shared value that produced it, a `basis` and a `confidence` band. The band comes from the rule weight decayed by the time gap between the two events. It is **not a calibrated probability**.

| Band | Strength | Meaning |
|---|---|---|
| strong | ≥ 0.7 | The same object, credential or process was observed on both sides within a short gap |
| moderate | 0.4–0.7 | A direct shared object, but one that is common for these roles or separated by a long gap |
| weak | < 0.4 | Circumstantial. On its own this link would not justify an incident |

The basis is one of:
- **observed:** both cited events contain the shared value;
- **inferred:** a statistical similarity rather than a shared value. Treat it as a lead to check.

The API and the graph show this text with each edge, as `interpretation`. The edges are ordered by event time, not arrival time, so late or out-of-order delivery does not reverse a handoff. Tests in `backend/tests/test_correlation.py` cover:
- unrelated simultaneous agents stay apart;
- shared but benign resources do not create incidents;
- missing and delayed events;
- sequence reconstruction.

## Why this is explainable

Every number in the score breaks down into named relationships. Each relationship carries the evidence fields that produced it and the two event ids it links. The UI and both reports show that breakdown. Nothing in the chain comes from a model's free text.

## Tunables

`window_s`, `tau_s`, `handoff_tau_s`, `notable_anomaly`, `min_edge`, `suspect_score`, `related_score` and `min_progression` can be edited by an admin in **Configuration → Correlation windows** (`PUT /api/config/engine`). Editing them replays the stored events.
