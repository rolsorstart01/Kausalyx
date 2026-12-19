# Roadmap after v0.2: follow-up work (not implemented)

Written 2026-12-18. Nothing in this file is implemented in v0.2. Each item gives the problem, a proposed approach, its risks and the tests that would show it works. The evidence behind each problem is in [results/v0.2-benchmark-report.md](results/v0.2-benchmark-report.md) and [results/v0.2-technical-report.md](results/v0.2-technical-report.md).

Rule for every item: develop on `dev`, choose settings on `val`, and touch `test` once per frozen detector. The kxeval-3 test split has now been used for v0.1, v0.2 and the original detector, so the next detector freeze needs a new test split: a new `DATASET_VERSION` and a new RNG namespace, generated **before** development starts.

## 1. DNS-based coordination

**Problem.** dns_staging has the weakest recall of any development family (5/9 on dev for v0.2). Two causes:
- The `dns_resolution` relationship decays with tau = 600 s, so a lookup more than about 11 minutes before the matching connection no longer links the two agents. That is a miss, not a late detection.
- The real host collector (`hostwatch`) cannot see DNS at all. In kxeval `dns_blind` runs, DNS chains depend entirely on the egress steps.

**Proposed approach.**
1. Make the DNS link independent of time decay when a name is rare in the fleet baseline (seen by at most one agent during warmup), up to the 4 h identity window. Keep the decay for common names.
2. Add a DNS source to the collector without root:
   - Linux: read `systemd-resolved` statistics or a stub resolver log when one is already enabled.
   - Windows: the DNS Client ETW provider, which needs admin rights, so make it an opt-in mode (see item 4).
   - Each source must be declared in the heartbeat's `observes` list.

**Risks.** Rare-name linking can join unrelated agents that use the same new SaaS endpoint, which would raise FPR on status_probe_burst-like benign activity. Resolver logs can expose internal hostnames, so retention and redaction need a decision.

**Tests.**
- A unit test with a link 30 min apart that is linked when the name is rare and not linked when it is common.
- kxeval dev and val: dns_staging recall, and status_probe_burst FPR held at or below its v0.2 value.
- On a Linux VM, a collector test that resolves a planted name and checks that a signed DNS event arrives.

## 2. Audit-sweep and shared-dataset false positives

**Problem.** On dev, v0.2 raises an incident for 11/14 audit_sweep instances and 15/17 shared_dataset instances. Both are one actor (or a set of readers) touching many agents' resources. The detector has no notion of an expected fan-out pattern.

**Proposed approach.** Learn per-identity fan-out from the warmup baseline: an identity that already reads many agents' resources in the baseline gets its `shared_resource` and `access` relationships down-weighted. Optionally, add an allow-list of maintenance identities through the existing engine config, which is admin-only and audited.

**Risks.**
- An attacker who uses an audit identity would be missed. The allow-list must be explicit and logged, and it must never be learned silently from production data.
- Down-weighting could reduce recall on fanout_exec and staged_exfil.

**Tests.**
- Unit tests for the down-weighting with a known baseline.
- kxeval val: audit_sweep and shared_dataset FPR, with recall on fanout_exec and staged_exfil unchanged within the Wilson interval.
- The held-out families ir_sweep and ci_artifact_relay are only measured on the next test split.

## 3. LLM grounding (AI analyst)

**Problem.** Under the stricter v2 checks, llama3.2 3B passed 0 of 12 clean incidents. Failures were schema errors, timeouts and invented ids. No larger model has been evaluated.

**Proposed approach.**
1. Constrain output with a JSON schema (grammar-constrained decoding where the backend supports it).
2. Pass only evidence ids and short summaries, and require every claim to cite an id from that list. Keep the existing rejection rule.
3. Evaluate one larger local model and one hosted model through the existing OpenAI-compatible backend, with the same 12 incidents plus a new held-out set.

**Risks.**
- A hosted model sends incident data off the machine. It must be opt-in and documented in the threat model.
- Constrained decoding can hide a model's uncertainty behind valid JSON.

**Tests.** The existing analyst failure-mode tests stay green. Report the pass rate per model on the v2 checks, with the planted prompt injection never accepted.

## 4. Native Linux validation and broader collector visibility

**Problem.** `hostwatch` was only exercised on Windows and in this Linux container's unit tests. Docker Compose was verified on Windows only. The collector cannot see file reads, DNS or short-lived processes.

**Proposed approach.**
1. Historical lab reproduction is omitted from this judge snapshot; see [the benign demo](judge-handoff/DEMO_AND_EVALUATION.md).
2. Run Compose on Linux and Podman.
3. Optional privileged mode, off by default:
   - an eBPF or `fanotify` reader for file reads and exec events, running as a separate small process with only the capabilities it needs (`CAP_BPF` and `CAP_PERFMON`, or `CAP_SYS_ADMIN` for fanotify) instead of root;
   - the main server stays unprivileged and receives signed events over the existing ingest API;
   - the heartbeat declares the mode.

**Risks.** A privileged component is a high-value target. Keep it small, keep it out of the server process, give it no network access except the ingest URL, and document how to run without it. eBPF needs a recent kernel.

**Tests.**
- A Linux CI job (none exists today) that runs the backend tests and a hostwatch smoke test.
- For the privileged mode: a test that a planted file read is observed and signed, and that the server refuses its events when the mode is not declared.

## 5. Smaller items found during v0.2

| Item | Problem | Proposal | Risk | Test |
|---|---|---|---|---|
| SQLite writes | `Service.ingest` commits each event (about 0.4 ms of 2.0 ms per event in the stress case) | Batch inserts per ingest request in one transaction | The connection is shared with API reads, so locking needs care | Concurrency test with ingest and reads; profile with `tools/profile_live_path.py` |
| Service baseline | The live service uses the shipped anomaly baseline, while kxeval fits a fleet baseline on warmup; the shipped baseline creates very large clusters on kxeval fleets | Document a per-deployment warmup fit (`kausalyx.training` already exists) and add a CLI step | A baseline fitted during an attack learns the attack | Fit on clean warmup, then evaluate on dev |
| Early warning | Incidents are raised only after an impact, so slow chains wait for the attacker | Add a "lead" state for cross-agent links without impact, shown but not notified | Alert fatigue | kxeval lead-time metric next to precision of leads |
| Collector outage | Recall under collector_outage is 0.615 on dev | Use the declared gap to keep a cluster open longer instead of decaying it | Longer windows raise FPR | kxeval by-condition table |
