# Development and benchmark timeline

Dates and results below come from the project's committed reports and Git history, not an independent replication. All detection measurements use synthetic telemetry; the detector and benchmark share an author. Different datasets, units and protocols mean rows **must not be treated as a direct improvement curve**.

| Date | Milestone | Recorded evidence |
|---|---|---|
| 17 Dec 2026 | Initial benchmark | 300 test runs: recall **79/102 (77.5%)**, false-positive rate **23/198 (11.6%)**, run level. [Report](../results/benchmark-report.md) |
| 18 Dec 2026 | v2 fresh final2 | Improved detector: recall **118/145 (81.4%)**, false-positive rate **23/255 (9.0%)**, run level; 400 runs. [Engineering report](../results/post-validation-report.md) |
| 18 Dec 2026 | v0.2 / kxeval-3 | Freeze `bd8155b`, 400 test runs: recall **173/216 (80.1%)**, false-positive rate **64/672 (9.5%)**, unit level. Same unit outcomes as v0.1 on this test; a later temporal fix was evaluated on dev/val only. [Report](../results/v0.2-benchmark-report.md) |
| 18 Dec 2026 | v1 / kxeval-4 | Detector frozen at `3ba232f`; 600 test runs: recall **240/305 (78.7%)**, false-positive rate **53/973 (5.4%)**, unit level. [Results](../v1/BENCHMARK_RESULTS.md), [protocol](../v1/BENCHMARK_PROTOCOL.md) |
| 18 Dec 2026 | Candidate and review fixes | `1.0.0rc1`; subsequent work separated demo/live stores and fixed review findings. [Release notes](../v1/RELEASE_NOTES.md) |
| 19 Dec 2026 | Windows validation | First run failed and led to fixes; second run recorded **18/18** checks with a non-elevated UAC-filtered admin token, not a separate standard-user account. [Recorded validation](https://github.com/rolsorstart01/Kausalyx/blob/99c1d07a64c916d5b522600a0053c07888e3f87d/docs/v1/WINDOWS_VALIDATION.md) |
| 19 Dec 2026 | Candidate review | PR #3 is based on PR #2 head `e27c264`; both are open. The release remains an untagged candidate. [PR #2](https://github.com/rolsorstart01/Kausalyx/pull/2), [PR #3](https://github.com/rolsorstart01/Kausalyx/pull/3) |

## Interpret the v1 result correctly

The kxeval-4 test was run once after freezing detector hash `693f5d3afbde9b32` and is now consumed. The shipped hash recorded in the release documentation is `df9471945ca0055f`: the **300/300 dev prediction identity check** is the bridge to the earlier test, not a fresh test of the shipped hash. Val and test were not rerun. No independent author review or real-world efficacy study is claimed.

Known weak spots on that synthetic test include DNS-only chains (**8/22**), shared-infrastructure DNS chains (**3/26**) and benign build-to-test handoffs flagged (**26/29**). The [results](../v1/BENCHMARK_RESULTS.md) include counts, confidence intervals and additional limitations.
