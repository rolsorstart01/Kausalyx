# Collectors (v1)

Kausalyx has two real collectors and one simulator. All send the same event schema ([TELEMETRY_SCHEMA.md](TELEMETRY_SCHEMA.md)) to `POST /api/ingest`.

| Collector | Runs | Sees | Use |
|---|---|---|---|
| `kausalyx.hostwatch` | as its own process on the host, outside the agents | process start/exit with ancestry, outbound connections per process, file create/modify/delete under watched directories, files an agent holds open, changes to listed config files, container lifecycle (if the docker CLI can reach a daemon) | production-shaped deployments |
| `kausalyx.collector` | inside a Python agent (PEP 578 audit hook) | file opens, socket connects, DNS lookups (`getaddrinfo`), subprocess launches, chmod, as raised by the interpreter | lab and Python agents |
| simulator | inside the server | synthetic fleet and scenarios | demos only; stored as simulated, in a store that refuses live telemetry |

## hostwatch

```bash
export KX_INGEST_TOKEN=...          # same value as the server
export KX_HOSTWATCH_KEY=...         # the server needs KX_COLLECTOR_KEYS=hostwatch=<same key>
python -m kausalyx.hostwatch --url https://kausalyx.example.internal \
    --agent "research=research_agent.py" --agent "coder=coder_agent" \
    --watch /srv/agents/shared --config /etc/agent-sandbox.yaml --interval 1.0
```

- `--agent name=substring` matches a process by name or command line; its children inherit the agent. Required: hostwatch reports only on configured agent process trees.
- `--watch DIR` (repeatable) snapshots files under DIR each poll.
- `--config FILE` (repeatable) hashes FILE each poll and reports content changes.
- Without `--url` it prints JSON lines (useful to see what it would send).

### What it cannot see

Stated in every heartbeat (`capabilities`) and shown in the Fleet page and in each incident's completeness rating:

| Capability | Status |
|---|---|
| process start | observed by polling; processes shorter than the interval can be missed |
| process ancestry | observed, parent chain up to 4 levels |
| outbound connections | observed per process; needs permission to inspect the process |
| file writes | observed under watched directories, by snapshot diff; attributed to an agent by path, not by process |
| file reads | **partial**: only files an agent process holds open when the poll runs. On Linux the read/write mode is known; elsewhere reported as `file_open` |
| DNS | **not observed** (no portable unprivileged source). Use the audit-hook collector or resolver logs |
| config changes | observed for listed files (content hash) |
| containers | only if the docker CLI can reach a daemon. hostwatch never needs the Docker socket otherwise |

### Privileges

hostwatch needs no root or administrator rights for agents that run as the same user. To inspect agents running as other users it needs the right to read their process information (on Linux, `/proc/<pid>` of those processes). It never needs the Docker socket; container events are an optional extra.

### Integrity

- Each event is HMAC-SHA256 signed with `KX_HOSTWATCH_KEY` over the canonical JSON of the event.
- Each collector instance (`hostwatch@<host>:<pid>:<random nonce>`) numbers its events from 1. The server reports gaps as `telemetry_gap` events and refuses a verified event whose number was already used under a different id (replay).
- The server refuses events older than `KX_MAX_EVENT_AGE_S` (7 days) or more than 300 s in the future.
- In secure mode, events from a source without a key, or with a bad signature, are rejected with a reason (and the raw body is kept as evidence).

### Start, stop, reconnect, buffering

- Start: the first heartbeat announces the instance, version, platform, configuration (interval, number of watched directories and config files, agent rules, signed or not) and capabilities. Processes already running are adopted without start events.
- Delivery: events are buffered and sent in batches of up to 50, on every heartbeat (15 s), or once the oldest has waited 2 s.
- Server unreachable: events stay buffered (at most 5,000; beyond that the oldest are dropped, counted in `dropped_unsent` and visible as a sequence gap) and are retried. The heartbeat reports `queue_depth`, `delivery_failures`, `consecutive_failures`, `connected`, `last_success_wall` and the last error class (never a URL or token).
- Stop: SIGTERM or Ctrl-C stops the loop and flushes the buffer.

### Health on the server

`GET /api/collectors` and the Fleet page show, per collector instance: status (reporting, stale, silent), last report and heartbeat age, version and platform, delivery state, queue depth and failed posts, events reported missing and how many of those later arrived, and the capability statements.

## Validation (v1)

What was actually run, and what that shows. Passing tests inside a container or a CI VM is not the same as validating a collector on a real workstation or server.

| Platform | What was run | Result | Status |
|---|---|---|---|
| **Linux (native kernel, unprivileged user)** | hostwatch as a dedicated non-root user against a real agent process (file create, file held open, TCP connect, exit), posting signed events to a secure-mode server; a 14 s server outage in the middle; SIGTERM during buffering. Environment: the development cloud sandbox (Linux 6.18 on a Firecracker microVM; `systemd-detect-virt` reports a container-style environment), not a standard distribution install | All event types arrived verified; the outage was absorbed by the buffer (5 failed posts, 0 events missing); SIGTERM flushed and exited 0. **Two collector bugs found and fixed**: hostwatch reported its own process tree (and its launcher) as the agent; one unreadable descriptor made psutil hide all of a process's open files (now read from `/proc/<pid>/fd` directly) | **Validated in one Linux environment.** Not yet run on a standard distribution host (Ubuntu, Debian, RHEL) or against a systemd unit |
| Linux (CI VM, Ubuntu) | full backend suite including `test_hostwatch.py` (real child process, file write, socket, config change; events signed, sequenced and accepted by the normaliser) | pass | test coverage |
| Linux (Docker image) | the server image, hardened (non-root, read-only, no capabilities): health, demo, restart, SIGTERM | pass, locally and in CI | server only; hostwatch is deliberately not in the image |
| **Windows (native workstation, non-elevated)** | `tools/win_validate.py` on the owner's Windows 11 workstation with a non-elevated token (Medium integrity; the account is a UAC-filtered administrator): real agent process, a server outage, Ctrl-Break stop, permission probe | Run 1 failed: psutil was missing from the runtime install, and Ctrl-Break lost buffered events. Both were fixed. Run 2: 18 of 18 checks passed, 0 events lost, CPU median 1.6 % of one core, peak RSS 29.6 MB. [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md) | **Validated on one workstation, non-elevated.** A separate standard-user account was not tested |
| Windows (CI VM) | full backend suite including `test_hostwatch.py` and the Ctrl-Break test on a GitHub-hosted Windows Server 2025 VM (administrator runner) | pass | test coverage |
| **macOS** | the same suite on a GitHub-hosted macOS 26 arm64 VM | pass | **Unsupported for v1.** It may work; nothing beyond the CI test was checked |

## Audit-hook collector

`kausalyx.collector.install(spool, identity, key, root, ...)` inside a Python agent appends signed, sequenced records to a spool file. The historical real-process lab is omitted from this judge snapshot. Limits: it lives inside the process it watches, so code that controls the process can stop it (that shows as a sequence gap or a silent collector, not as forged events, because it cannot sign without the key); native extensions that make syscalls directly are not seen.
