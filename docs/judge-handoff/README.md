# Kausalyx: judge handoff

**Find the chain behind the signal.** Kausalyx is a release-candidate platform for correlating security telemetry across AI agents and reconstructing evidence-backed incidents. It is not a general-purpose SIEM or a claim of real-world attack detection.

**Status (19 December 2026):** `1.0.0rc1`, not a tagged v1.0 release. The evaluated release-candidate snapshot is `99c1d07a64c916d5b522600a0053c07888e3f87d` on [`claude/kausalyx-v1`](https://github.com/rolsorstart01/Kausalyx/tree/99c1d07a64c916d5b522600a0053c07888e3f87d). [PR #3](https://github.com/rolsorstart01/Kausalyx/pull/3) depends on [PR #2](https://github.com/rolsorstart01/Kausalyx/pull/2); both await owner review. Repository access must be granted separately if required.

## Start here

- [How it works](HOW_IT_WORKS.md) — capabilities, boundaries and evidence labels.
- [Timeline and benchmarks](TIMELINE.md) — milestones, results and links to underlying reports.
- [Safe demo and evaluation](DEMO_AND_EVALUATION.md) — clean Windows setup, a benign scenario and development-only tests.
- [Release notes](../v1/RELEASE_NOTES.md), [benchmark protocol](../v1/BENCHMARK_PROTOCOL.md), [known limitations](../v1/KNOWN_LIMITATIONS.md).

## Evidence, not promises

A fresh Windows runtime install, local API demo, automated suites and frontend build were checked on 19 December 2026; details and exact outcomes are in the [demo guide](DEMO_AND_EVALUATION.md). Claude's earlier Windows collector validation reported 18/18 checks on one workstation using a **non-elevated UAC-filtered administrator account**, not a separate standard-user account. Its [full record at the candidate commit](https://github.com/rolsorstart01/Kausalyx/blob/99c1d07a64c916d5b522600a0053c07888e3f87d/docs/v1/WINDOWS_VALIDATION.md) distinguishes what was and was not tested.

The benchmark is synthetic, created by the detector's author, and does not establish effectiveness on real attacks. A test split evaluated once is **consumed**, not a fresh held-out set for further tuning. The latest tested release code has only a development-split identity check bridging it to the earlier frozen test result.
