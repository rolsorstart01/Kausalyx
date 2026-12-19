# Architecture

> For v1 see [v1/ARCHITECTURE.md](v1/ARCHITECTURE.md). This page describes v0.x and is kept for the record.

```mermaid
flowchart LR
  subgraph Sources
    SIM[Simulator<br/>synthetic fleet]
    LAB[Lab agents<br/>real processes]
  end
  LAB -- audit hook --> COL[collector.py<br/>HMAC-signed spool]
  SIM --> ING
  COL -- POST /api/ingest<br/>ingest token --> ING[normalize.py<br/>validate, dedup, timestamps]
  ING --> INT[integrity.py<br/>HMAC + sequence gaps]
  INT --> DB[(SQLite<br/>events, incidents,<br/>audit chain)]
  INT --> ENG
  subgraph ENG[Correlation engine - in memory]
    R1[1. Rules<br/>policy.py]
    R2[2. Anomaly model<br/>anomaly.py]
    COR[Relationships +<br/>union-find clusters<br/>correlation.py]
    R1 --> COR
    R2 --> COR
  end
  ENG --> REC[reconstruct.py<br/>9 questions, tagged statements]
  ENG --> GR[graph.py<br/>evidence-backed graph]
  REC --> AN[3. Analyst<br/>analyst.py - untrusted]
  REC --> AL[alerting.py<br/>in-app / email / webhook]
  REC --> RESP[response.py<br/>workflow, two-person isolation]
  RESP --> ADP[Isolation adapter<br/>none / simulated / lab]
  API[api.py FastAPI + WebSocket] --- REC & GR & RESP & DB
  UI[React app] -- JWT --> API
```

## Data flow

1. **Collection.** Events come from the simulator or from `collector.py`. The collector is a PEP 578 audit hook running inside the agent process, so the record comes from the interpreter, not from what the model says it did. Records are sequenced and signed with HMAC-SHA256 per source.
2. **Normalisation.** Each event is validated against the pydantic schema (`schema.py`), has its timestamp checked (events too far in the future are rejected unless replay is enabled), is deduplicated by id, and gets an integrity status: `verified`, `unsigned` or `invalid`. Invalid events are stored but flagged, never silently dropped. A gap in the sequence produces a `telemetry_gap` meta-event.
3. **Scoring.** Each event gets deterministic findings (`policy.py`), an anomaly percentile from the per-role sequence model (`anomaly.py`) and a single-event severity. The single-event severity is what a conventional monitor would alert on, and it is kept for comparison.
4. **Correlation.** The engine (`correlation.py`) looks back through indices for relationships with earlier events, merges related events into clusters, then scores and classifies each cluster. See [correlation.md](correlation.md).
5. **Reconstruction and graph.** For a cluster, `reconstruct.py` answers nine questions: what happened, in what order, how the events are connected, which boundaries were crossed, what is uncertain or unknown, which agents were involved, when it started, what was affected, and what should happen next. Each statement is tagged `observed`, `inferred`, `hypothesis` or `unknown`, with evidence ids. `graph.py` builds nodes (agents, sandboxes, hosts, workloads, events, resources, endpoints, credentials) and edges. Every edge carries its evidence event ids.
6. **Response.** Analysts change status, assign, escalate and notify. Only admins confirm. Isolation is requested by one user, approved by a *different* user, and runs only through the adapter configured in `KX_ISOLATION_ADAPTER`. Every action goes into a hash-chained audit log.

## Persistence

SQLite with ordered SQL migrations (`migrations/`). On startup, the in-memory engine is rebuilt by replaying the stored events in order, so incidents survive restarts. Postgres was in the brief; SQLite was chosen to keep the system to a single process with no setup. See [limitations.md](limitations.md).

## Auth and roles

JWT bearer tokens (HS256, secret from `KX_JWT_SECRET`) and scrypt password hashes.

| Role | Can |
|---|---|
| viewer | read everything |
| analyst | plus investigate, assign, escalate, notify, request and decide isolation, run the analyst, run demos |
| admin | plus confirm incidents, edit policies, engine settings and destinations, manage users, reset demo data |

Collectors authenticate to `/api/ingest` with a separate ingest token. The WebSocket takes the JWT as a query parameter.
