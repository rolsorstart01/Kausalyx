# Correlation rules (v1)

Code: `CorrelationEngine._relate` and `_dns_link` in `backend/kausalyx/correlation.py`.

Every relationship joins two events and carries: rule, strength, basis (observed or inferred), **evidence class**, source and target event ids (`evidence_refs`), both timestamps and the gap (`dt_seconds`), an `order_uncertain` flag, rule-specific evidence (resource, credential id, address, similarity …) and a one-sentence explanation.

**Strength** = base weight × exp(−|Δt| / τ). An edge below `min_edge` (0.20) is dropped.

**Evidence class:**

| Class | Meaning | Which rules |
|---|---|---|
| observed | An identical value links the two events: the same file written then read, the same permission target, the same credential, a parent and child process, or an address never seen in the baseline passed from one agent to another through DNS. | data_handoff, permission_enables, credential_reuse, process_lineage, dns_resolution with an unseen endpoint |
| correlated | Both events are observed and share something, but the sharing alone does not show that one led to the other. | shared_resource, shared_endpoint, followed, other dns_resolution |
| inferred | A statistical similarity, not a shared value. A lead to check, not a fact. | colocated_novel_activity, sequence_similarity |

## The rules

| Rule | Fires when | Base weight | τ (decay) | Look-back | Class |
|---|---|---|---|---|---|
| **data_handoff** | One agent writes (create, write, rename) a file that a different agent later reads | 0.85 × (0.25 + 0.75 × reader rarity): a hand-off between roles that normally exchange that family of files is weak | 3600 s | 4 h | observed |
| **permission_enables** | One agent changes permissions on an object a different agent then uses | 0.80 | 3600 s | 4 h | observed |
| **credential_reuse** | Two agents use the same credential id | 0.85, or 0.255 when both roles already use it in the baseline (a deployment identity) | 3600 s | 4 h | observed |
| **process_lineage** | A process in one sandbox (or agent) is the child of a process in another, same host, by pid/ppid | 0.90 | 3600 s | 4 h | observed |
| **dns_resolution** | A DNS answer for an address, then a connection to that address (see below) | 0.15 to 0.70 | 600 s or 3600 s | 4 h | observed or correlated |
| **shared_endpoint** | Two agents connect to the same endpoint within the window | 0.55 × (0.3 + 0.7 × rarity) | 600 s | 15 min | correlated |
| **shared_resource** | Two agents access the same rarely-shared resource within the window | 0.50 × rarity | 600 s | 15 min | correlated |
| **followed** | The same agent's next notable step | 0.50 | 300 s | 15 min | correlated |
| **colocated_novel_activity** | Two agents touch different objects in the same location that neither role uses in the baseline | 0.45 × min rarity | 1800 s | 15 min | inferred |
| **sequence_similarity** | An agent repeats another agent's recent action sequence (bigram Jaccard ≥ 0.5) | 0.45 × similarity | 600 s | 15 min | inferred |

### DNS (v1)

`dns_resolution` depends on what the fleet baseline knows about the name and address (`baseline.endpoint_profile`):

| Endpoint | Base | τ | Kind recorded |
|---|---|---|---|
| Shared infrastructure: the address answers for other names, or 3+ roles reach it | 0.15 | 600 s | `shared_infrastructure` |
| Never seen in the baseline, across agents, and the connecting agent has no answer of its own | 0.70 | 3600 s | `unseen_endpoint_passed_on` (an identity link) |
| ... but two or more other agents resolved it themselves (a fleet-wide lookup) | 0.30 | 600 s | `connecting_agent_resolved_it_too` |
| Otherwise, across agents | 0.60 | 600 s | `seen_endpoint` |
| Otherwise, within one agent | 0.45 | 600 s | `seen_endpoint` |

**Late DNS.** Resolver logs often arrive after the connections they explain. When a DNS answer arrives, the engine looks for connections to its addresses that are already stored and links them (`delivery: late_dns`). The edge still points from the answer to the later connection.

## Time and order

- Every edge points forward in event time.
- **Directional rules** (data_handoff, permission_enables) are oriented by meaning (writer to reader, permission change to use) and kept only if that order is possible within the clock skew between the two hosts: 30 s between hosts, 1 s on one host. A pair inside that tolerance but in the wrong timestamp order is kept with `order_uncertain: true` and decays on the absolute gap.
- **Symmetric rules** (shared resource, shared endpoint, credential, co-located, sequence) are oriented strictly by event time. Arrival order never decides direction.
- process_lineage points forward in event time and records which event is the parent process.
- A late notable event links forward to its agent's next notable step (`delivery: late_source`).
- Time-window rules measure the window from the late event's own timestamp; an event may arrive up to `late_tolerance_s` (1800 s) behind the newest event and still be related.

## How edges add up

Edges feed the cluster's evidence with a noisy-OR, with repeated observations grouped: co-access rules (shared_resource, shared_endpoint, colocated_novel_activity, sequence_similarity, dns_resolution) once per rule and pair of agents, at their strongest; same-agent edges at half weight, grouped per agent. Identity links always count individually.

## Tests

`backend/tests/test_correlation.py`, `test_v1_correctness.py` (ordering, skew, lineage direction, restart and duplicate idempotence), `test_v1_dns.py` (late DNS, endpoint profiles, fleet-wide lookups), `test_v1_fp.py` (grouping, solo rule, tool boundary). `benchmark/tools/edge_audit.py` checks over a whole split that no edge points backwards beyond the skew.
