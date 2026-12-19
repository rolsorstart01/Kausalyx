# Known limitations

> For v1 see [v1/KNOWN_LIMITATIONS.md](v1/KNOWN_LIMITATIONS.md). This page describes v0.x and is kept for the record.

These are stated plainly so that nobody mistakes Kausalyx for more than it is. Updated 2026-12-17, after independent validation. Items marked **(2026-12-18)** were changed by the post-validation work; see [results/post-validation-report.md](results/post-validation-report.md).

## Detection

**(v0.2, 2026-12-18)** Benchmark v3 held-out test, all synthetic:
- recall 0.801 (173/216) and FPR 0.095 (64/672);
- DNS chains 0.40–0.50;
- audit sweeps and similar fan-out activity flagged in 53–86 % of instances;
- recall about 0.71 when telemetry is lossy or a collector goes dark.

Detection latency is the attack's own pace: incidents need an impact step, so a 40-minute chain is raised about 40 minutes in. The kxeval-3 test split has now been used, so the next detector change needs a new test split. See [results/v0.2-benchmark-report.md](results/v0.2-benchmark-report.md) and [roadmap-v0.3.md](roadmap-v0.3.md).

1. **The benchmark is independent of the detector code, not of its author.** The generator never imports the detector, and its families, fleets and delivery faults were written separately. But both were written by the same author, so they probably share blind spots. All telemetry is synthetic. Nothing here shows performance against real attackers. See [results/benchmark-report.md](results/benchmark-report.md).
2. **(2026-12-18)** On the fresh final split the improved detector misses about 1 in 5 chains (recall 0.814) with FPR 0.090; slow chains now reach 0.86 and partial chains are raised with fewer than 3 stages. DNS-based chains remain weak (0.47). The original text follows. **About 1 in 4 coordinated chains is missed** on held-out data (recall 0.775, 95% CI 0.68–0.85). Slow chains are the weakest case (slow_relay recall 0.30), because cross-agent links are only inferred inside a fixed time window. Chains with fewer than 3 kill-chain stages in order are not raised, even when they cross agents.
3. **(2026-12-18)** Staged rollouts by a credential's owner now raise an incident in 11–15 % of runs (was 73 %), but audit sweeps and dataset refreshes still do in about half. Original: **Benign multi-agent change is often flagged.** Config rollouts raise an incident in 73% of runs, audit sweeps and endpoint bursts in 36%. Kausalyx has no knowledge of change windows, tickets or approved maintenance.
4. **Detection is late.** The median incident is raised 207 s after the first attack event, against a median chain length of 194 s. It reconstructs chains; it does not stop them early. The true first event is in the reconstruction 57% of the time.
5. **The held-out seeds have now been seen.** Any detector change must be validated on new seeds, and the first result stays on record.

## Telemetry

6. **The host collector (`python -m kausalyx.hostwatch`) is real but limited.** It polls with psutil about once a second.
   - **It observes:** process start, exit and ancestry; outbound connections; file create, write and delete under watched directories; config-file changes; and container lifecycle when the docker CLI is present.
   - **It does not observe:**
     - file reads;
     - DNS queries;
     - processes that start and exit between polls;
     - syscalls;
     - anything inside a container that does not show up as a host process.

   Its heartbeat declares exactly this, and the Agent Fleet page shows it. Agents are matched by a process-name or command-line rule, and descendants inherit the match. File events are attributed by path, so a file written by one agent into another's directory can be misattributed. Container events cover every container on the host, not only agent containers (an end-to-end run on the development machine also reported another project's container health checks).
7. **The in-process audit-hook collector** (`kausalyx.lab`) can be disabled or read by code running in the same process. Use `hostwatch` for anything that matters.
8. **No kernel, eBPF or ETW collection.** That is the step needed for real host-level assurance.
9. **Collector health is in-memory.** The collector list empties when the server restarts until each collector sends its next heartbeat.

## AI analyst

10. **(2026-12-18)** Under the stricter v2 checks llama3.2 passed 0 of 12 clean incidents (see analyst-evaluation-v2.md). Original: **Small local models mostly fail the grounding checks.** With llama3.2 (3B, CPU) on 12 held-out incidents, 8 of 12 clean answers were rejected (schema errors, timeouts or invented ids), and only 2 were accepted and named every attacker. The planted prompt injection was never accepted. See [results/analyst-evaluation.md](results/analyst-evaluation.md). Larger models were not evaluated.
11. **The analyst is advisory.** Wording that cites only real evidence can still mislead.

## Platform

12. **SQLite and a single process.** Not built for multi-node use or high write volume. Engine state is rebuilt by replay at start, so startup time grows with stored events.
13. **Rate limits are in memory and per process.** **(2026-12-18)** Login is now throttled; there is still no token revocation. Tokens expire after `KX_TOKEN_TTL_S`.
14. **(2026-12-18) Fixed:** secure mode is the default and enforces signatures; `KX_MODE=dev` is the labelled exception. Original: **Signature enforcement is off by default** (`KX_REQUIRE_SIGNATURES=0`), so that the simulator and demo work. Unsigned sources are labelled, not rejected.
15. **Email** reports SMTP acceptance only. Compose ships Mailpit, a local test inbox.
16. **Docker Compose was verified on Docker 29.10.1 on Windows:**
    - the build succeeds, the health check passes, the container runs non-root with no capabilities and a read-only root filesystem, data persists across restart, and it stops cleanly in about 1 s;
    - not tested on Linux hosts or under Podman.
17. **The demo replays a scenario** at accelerated speed. Its latency figures are simulated event time, not production measurements.
