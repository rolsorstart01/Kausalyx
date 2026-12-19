# Performance profile (v1)

Measured 2026-12-18 with `python tools/perf_profile.py --events 2000` on the development machine: a 4 vCPU Linux cloud VM, Python 3.13, SQLite in WAL mode on local disk. The workload is synthetic (`kausalyx.simulator`: six background agents plus a coordinated relay, 2,000 events). The script starts its own server in secure mode with a temporary database, so nothing else shared the process.

These numbers describe this machine and this workload. They are not a capacity claim.

## Latency, by component

| Component | What is timed | p50 | p95 | p99 | max |
|---|---|---|---|---|---|
| Engine, per event | `Pipeline.ingest_raw` in-process: normalise, score, relate, merge, rescore, incident tracking | 0.09 ms | 0.37 ms | 0.54 ms | 4.1 ms |
| Ingest HTTP, 1 event per request | client round trip of `POST /api/ingest`: JSON, auth, SQLite transaction, engine | 1.74 ms | 2.29 ms | 3.03 ms | 6.4 ms |
| Ingest HTTP, 50 events per request | same, one transaction for 50 events | 18.3 ms | 22.0 ms | 22.3 ms | 22.4 ms |
| Live update, 1 event per request | `POST` sent until the matching `{"type":"event"}` arrives on an authenticated WebSocket | 1.47 ms | 2.03 ms | 2.68 ms | 6.1 ms |
| Live update, all requests | same, including events inside 50-event batches (an event waits for its batch to commit) | 10.0 ms | 25.6 ms | 32.1 ms | 36.4 ms |
| Read: incident list | `GET /api/incidents` | 1.4 ms | 1.9 ms | | 3.2 ms |
| Read: incident (reconstruction) | `GET /api/incidents/{id}` | 2.8 ms | 3.7 ms | | 4.0 ms |
| Read: incident graph | `GET /api/incidents/{id}/graph` | 1.9 ms | 3.3 ms | | 3.6 ms |
| Read: events page | `GET /api/events?limit=200` | 4.7 ms | 6.0 ms | | 6.7 ms |

Engine stage means per event: normalise 37 µs, score 35 µs, relate 45 µs, rescore 10 µs, merge 2.5 µs, incident tracking 0.6 µs.

Batched throughput (50 events per request, one client): about 2,700–3,100 events per second.

All 2,000 events sent were received on the WebSocket; none were dropped.

## Detection latency is a different thing

The figures above are processing latencies. How long after a chain starts Kausalyx raises an incident depends mostly on the chain itself: on the held-out benchmark the median is 227 s from the first malicious event, of which 182 s is waiting for the chain's later steps to happen; once the defining evidence has been delivered the excess is 0 s median, 16 s p95 ([BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) §4).

## What the profile found and fixed

The first run showed the server needing about 14 s to stop after SIGTERM. A WebSocket handler waited for the next queued update (up to the 15 s keep-alive tick) before noticing that its client had gone, and server shutdown waited for those handlers. The handler now waits on the client's `receive()` alongside the update queue; shutdown measured 0.16 s after the fix (commit `3ba232f`). Docker's stop grace period (20 s in `docker-compose.yml`) had been hiding this.

## Limits that matter more than these numbers

- One process, one engine, one SQLite connection: ingest is serialised. Sustained load above a few thousand events per second on one node is not supported.
- The engine keeps every correlated event in memory for the correlation windows (up to 4 h for identity links). Memory grows with fleet size and event rate; it was not profiled at scale.
- A restart replays every stored event through a fresh engine. Start-up time grows with the stored history; retention (`kausalyx.admin retention`) bounds it.

## Reproduce

```bash
. venv/bin/activate        # with backend/requirements-dev.txt installed
python tools/perf_profile.py --events 2000 --out profile.json
```
