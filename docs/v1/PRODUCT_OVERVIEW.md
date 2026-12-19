# Kausalyx v1: product overview

**Find the chain behind the signal.** Kausalyx reconstructs security incidents that span several AI agents.

## The problem

A fleet of AI agents (research, coding, support, operations) shares hosts, files, credentials and networks. One agent reads a config file. Another writes to a shared cache. A third changes a permission. A fourth makes an outbound connection. Each step looks routine to a monitor that watches events one at a time. Together they can be a hand-off chain: collection, staging, permission change, egress.

Kausalyx correlates telemetry across agents, builds an incident graph from evidence, and tells an investigator what happened, in what order, which agents took part, what is observed and what is only inferred, and what is missing.

## What v1 does

| Area | What it does |
|---|---|
| Collection | `hostwatch`, an out-of-process host collector (processes, connections, file changes, open files, config changes), signed and sequenced, with heartbeats that state what it cannot see. A PEP 578 audit-hook collector for Python agents in the lab. A labelled simulator for demos. |
| Ingest | Validated schema, per-source HMAC signatures, sequence numbers with gap and replay detection, age limit, size and rate limits, explicit rejection reasons. |
| Detection | Per-role anomaly model, deterministic policy rules, ten cross-agent relationship rules, clustering and an escalation ladder that stops at "suspected". |
| Reconstruction | Timeline, graph and a ten-section explanation, every statement labelled observed, correlated, inferred, suspected or unverified; a telemetry completeness rating per incident. |
| Workflow | Lifecycle New, Investigating, Confirmed, Benign / false positive, Resolved, Reopened, with who and when. Assignment, escalation, notifications. |
| Response | Kausalyx recommends containment; it never contains on its own. Isolation needs a configured adapter, a request from one person and a decision from a different admin who restates the workload. |
| Analyst (experimental) | Optional LLM summary, grounded in the reconstruction and rejected when it cites evidence that does not exist. Off unless configured. |

## What Kausalyx is not

- Not a SIEM, an EDR or a prompt-injection detector.
- It does not establish intent. "Suspected coordinated incident" is the highest level the software reaches; only an admin can confirm.
- It does not act on agents by itself.
- It has not been shown to detect real-world attacks. All benchmark data is synthetic ([BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md)).

## Who it is for

An engineer or security lead who runs a few to a few dozen agents on one or a few hosts and wants to know, when something looks odd, whether it is one agent's activity or a chain across agents, and what evidence supports that.

## Deployment shape

One server process (FastAPI, SQLite, in-memory correlation engine) behind a reverse proxy, a web app it serves itself, and one collector per host. See [DEPLOYMENT.md](DEPLOYMENT.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

## Status

v1.0.0rc1 is a release candidate. Which acceptance gates it meets, and which it does not, is in [V1_RELEASE_CHECKLIST.md](V1_RELEASE_CHECKLIST.md). Limits are in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
