# Known limitations (v1.0 candidate)

Stated plainly so that nobody mistakes Kausalyx for more than it is. This replaces [../limitations.md](../limitations.md) for v1.

## Evidence base

1. **All detection figures are on synthetic telemetry.** One author wrote the benchmark world, the scenarios, the detector and the protocol, so they probably share blind spots. Nothing here measures performance against real attackers or real agent fleets.
2. **The kxeval-4 test split is consumed.** It was run once for the frozen v1 detector and must not be described as held out again. The kxeval-3 test split was consumed in v0.2. Any detector change after v1 needs a new, unseen test split.
3. The shipped code has detector hash `df9471945ca0055f`; the held-out run was of `693f5d3afbde9b32`. Dev predictions are identical between the two (300/300), and the code changes between them do not touch detection, but val and test were not re-run.

## Detection (held-out kxeval-4 test, synthetic)

4. **About 1 in 5 coordinated chains is missed:** recall 0.787 (240/305). FPR 0.054 (53/973).
5. **Expected agent-to-agent pipelines look like attacks.** ci_artifact_relay (a build agent hands an artefact to a test agent that runs it) was flagged 26 of 29 times, half of all test false positives. Kausalyx has no way to declare an expected pipeline.
6. **DNS-only and shared-infrastructure chains are weak:** dns_tunnel_relay 8/22, dns_shared_infra_relay 3/26.
7. **A missing key step usually loses the chain:** key_step_missing 11/28. When the minimum defining evidence never arrives recall is 0.176 (6/34). The completeness panel says so rather than guessing.
8. Single-agent progressions are still sometimes raised (solo_exfil 6/46).
9. **Detection follows the attack's pace.** Median 227 s from the first malicious event, mostly the chain's own duration; once the defining evidence arrives the excess is 0 s median, 16 s p95. Kausalyx reconstructs; it does not block.
10. A weak link can merge a large unrelated cluster into an incident (baseline defect D9, not fixed).
11. No knowledge of change windows, tickets or approved maintenance.

## Collection

12. **Host collector (`hostwatch`) is a poller**, about once a second, using psutil. It misses processes that start and exit between polls, sees file reads only while a file is held open, and does not observe DNS. No kernel, eBPF or ETW collection.
13. **Platforms.** Linux: validated natively in one environment (a development sandbox VM), not on a standard distribution host or under systemd. Windows: validated on one Windows 11 workstation with a non-elevated token (a UAC-filtered administrator account), not with a separate standard-user account, not under a service wrapper and not in a long soak run (see [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md)). **macOS: unsupported** for v1.
14. Agents are matched by process name or command line; file events under watched directories are attributed by path and can be misattributed between agents that share a directory.
15. A compromised collector that keeps its heartbeat and sequence numbers going can lie undetected. An agent with root on its host can stop the collector (seen as a silent collector, not as an attack).
16. The in-process audit-hook collector can be disabled by code in the same process. Use `hostwatch` for anything that matters.
17. Collector health is kept in memory and reappears after a restart only when each collector next sends a heartbeat.

## Platform and security

18. **SQLite, single process.** Ingest is serialised (about 2,700–3,100 events/s batched on a 4 vCPU VM). Not built for multiple nodes. Start-up replays stored events, so it grows with history; retention bounds it. Memory at large fleet sizes was not profiled.
19. **No token revocation.** A stolen token is valid until it expires (`KX_TOKEN_TTL_S`, 8 h by default).
20. Rate limits are in memory and per process; behind a proxy every client shares one address.
21. The audit log can be rewritten by someone with write access to the database file. Ship it elsewhere if that matters.
22. Retention has no built-in schedule; run it from cron or a timer.
23. Email status means SMTP acceptance, not delivery.
24. No isolation adapter for real infrastructure. `lab` stops only processes the local lab started.
25. The AI analyst is advisory. Small local models mostly fail its grounding checks; wording built only from real ids can still mislead.
26. No frontend automated tests; browser checks were manual and in Chromium only.
27. `KX_BOOTSTRAP_USERS` is read by the configuration but unused.

## Deferred to v1.1

| Item | Reason it matters |
|---|---|
| Declared agent pipelines (expected hand-offs) to cut ci_artifact_relay-type false positives | Largest false-positive source |
| Better DNS evidence (resolver logs as a collector source; DNS-only exfiltration patterns) | Weakest chain families |
| Cap or explain cluster merges through weak edges (D9) | Precision and explainability |
| Token revocation and session list | Security |
| Native collector validation on Ubuntu/Debian under systemd, and on Windows with a separate standard-user account and a service wrapper | Platform claims |
| An event-driven collector (eBPF on Linux, ETW on Windows) | Missed short-lived processes and reads |
| Cross-checking a collector against a second source | Compromised-collector risk |
| Audit log export to append-only storage; scheduled retention | Operations |
| Frontend tests (component and end-to-end) | Regression safety |
| A new held-out split, written or reviewed by someone other than the detector's author | Credibility of detection figures |
