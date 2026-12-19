# Incident reconstruction (v1)

Code: `backend/kausalyx/reconstruct.py` (timeline, statements, explanation, completeness), `graph.py` (graph), `response.py` (lifecycle). API: `GET /api/incidents/{id}` (reconstruction), `GET /api/incidents/{id}/graph`, `GET /api/incidents/{id}/history`, `GET /api/incidents/{id}/report` (Markdown). UI: Investigation page (tabs reconstruction, explanation, evidence, AI analyst, response) and Incident Graph page.

## 1. Labels

Every statement the reconstruction makes carries one label, and names its evidence (event ids, relationship ids).

| Label | Meaning |
|---|---|
| observed | Straight from a record: an event as collected, or a link resting on an identical value. |
| correlated | Two observed events share something, but the sharing alone does not show that one led to the other. |
| inferred | A statistical similarity. A lead to check, not a fact. |
| suspected | An interpretation of correlated evidence (for example "this may be one coordinated sequence"). Never proof of intent. |
| unverified | Not derived from evidence: alternative explanations and recommended steps. |

The reconstruction tab's "What happened" uses observed facts, links labelled by their evidence class ("observed link", "correlated link", "inferred link") and hypotheses.

## 2. The ten-section explanation

| # | Section | Built from |
|---|---|---|
| 1 | Incident summary | classification, agents, events, relationships, score, severity |
| 2 | Suspected behaviour | the chain's stage progression and impacts, labelled suspected; for non-suspected incidents, what was observed |
| 3 | Agents involved | per agent: role, sandbox, host, event count, stages |
| 4 | Event sequence | the timeline in event-time order, each event observed, with late arrivals marked |
| 5 | Key relationships | the strongest cross-agent links: rule, agents, explanation, evidence class, order uncertainty |
| 6 | Supporting evidence | policy findings, boundary crossings, impacts, each with its event |
| 7 | Alternative benign explanations | per rule present, the routine activity that produces the same shape (a scheduled export, a shared service identity, a CDN …), labelled unverified |
| 8 | Missing evidence | missing stages, telemetry gaps, collector limitations, events that only inferred links connect |
| 9 | Confidence and why | chain status, evidence classes counted, completeness rating; stated as a rating of evidence, not a probability |
| 10 | Recommended investigation steps | what to check next, labelled unverified |

## 3. Timeline

Each item: time, agent, sandbox, host, category, event type, resource, action, policy, source, integrity, simulated flag, anomaly, severity, stage, why it is notable, incoming links, and `late` with `late_by_s` when the event arrived more than the clock skew (30 s) after later events had been seen.

Filters in the UI: agent, process (for process and tool events), event type, time range, late arrivals only, with a count of shown events.

## 4. Graph

Nodes: agents, sandboxes, hosts, workloads, events, resources, endpoints, credentials. Event nodes carry `late_by_s`.

Edges: structural (`ran_in`, `hosted_on`, `member_of`, `performed`, `next_by_agent`, `accessed`, `executed`, `communicated_with`, `used_credential`, `violated_policy_for`, `depended_on`), each with its evidence event, and correlation edges. Every correlation edge carries type (rule), source and target event, evidence refs, both timestamps and the gap, strength, basis, evidence class, order uncertainty and an explanation. The graph and the timeline are built from the same engine state; a relationship id in one is the same id in the other (the v1 rename of the structural edge to `next_by_agent` removed an id collision that hid `followed` correlation edges).

The graph page can filter observed and inferred links; selecting an edge shows its evidence class, times, explanation and evidence events.

## 5. Telemetry completeness

Per incident, a rating with reasons:

| Rating | When |
|---|---|
| degraded | a telemetry gap or silent collector on the incident's hosts in its time window, or an event that failed signature verification |
| partial | no such failure, but late arrivals, stages between observed ones not seen, unsigned sources, or declared collector limitations (for example hostwatch cannot see DNS) |
| complete | none of the above |

The rating lists the gap events, late events with how late, failed and unsigned events, missing stages and collector limitations. It is a rating of what was seen, not a probability that the reconstruction is right.

## 6. Lifecycle

| From | To |
|---|---|
| new | investigating, confirmed, benign, resolved |
| investigating | confirmed, benign, resolved |
| confirmed | resolved |
| benign (false positive) | reopened, resolved |
| resolved | reopened |
| reopened | investigating, confirmed, benign, resolved |

- Analysts change status with `POST /api/incidents/{id}/status` (`{"status": ..., "note": ...}`); marking benign needs a note of at least 10 characters.
- **Confirmed** is reached only through `POST /api/incidents/{id}/confirm` by an admin with a written verification note.
- Executing an approved isolation moves a new or reopened incident to investigating.
- Every change is a row in `incident_status_history` (from, to, actor, time, note), append-only by trigger, shown in the Response tab as Status history.

## 7. Containment

Kausalyx recommends; it does not act. Isolation of a workload: an analyst requests it with a reason; a **different** admin decides, restating the workload id; the request expires after `KX_ISOLATION_REQUEST_TTL_S` (1 h); one pending request per workload; the workload must still be part of the incident; it runs only through the configured adapter (`none` by default, `simulated`, or `lab` which only stops processes the lab started).
