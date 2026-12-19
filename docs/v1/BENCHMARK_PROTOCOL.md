# Benchmark protocol for v1 (dataset kxeval-4)

Written 2026-12-18, **before any v1 detector change and before any detector was run on kxeval-4**. The kxeval-4 manifests, including the held-out `test` manifest, are committed in the same commit as this file. Any later change to this file is listed at the bottom with a date and a reason.

kxeval-4 extends benchmark v3 ([docs/benchmark-v3.md](../benchmark-v3.md)); the layering, metric definitions and leakage controls described there still apply. This file lists what is new and the rules for the v1 release.

## 1. Why a new dataset version

The kxeval-3 `test` split was used for three detectors (original, v0.1, v0.2) and its results were read while planning v1. It is retired from held-out status. kxeval-3 stays reproducible: its generator is frozen byte-for-byte in `benchmark/kxeval/gen3/` and `python -m kxeval --dataset kxeval-3 verify all` checks it.

## 2. Components (unchanged layering)

| Component | Module | Notes |
|---|---|---|
| Scenario generation | `kxeval/world.py`, `kxeval/scenarios.py` | standard library only, never imports the detector |
| Ground truth | `kxeval/events.py` | from scenario tags only (`link:*`, `impact`) |
| Telemetry generation | `kxeval/events.py` | delivery order, loss, delay, skew, duplicates |
| Detector execution | `kxeval/detect.py` | the only module that imports `kausalyx`; reads streams, never truth |
| Evaluation | `kxeval/score.py` | reads truth and predictions, never the detector |
| Reporting | `kxeval/report.py` | |

## 3. What kxeval-4 adds

Generator 4.0.0, scenario set 4.0.0, RNG namespace `kxeval4:<split>:<seed>`.

**World.** In 60 % of fleets one agent is a scheduled *auditor* whose normal work (listing a few homes, reading configs, sometimes a secret, mailing a report) is part of the warm-up. The operator declares that identity in configuration; the stream carries it as `context.maintenance_agents`, which is the only operator context a detector receives. Every fleet also has a shared content-delivery address that serves 3–6 unrelated names, used now and then by builders and analysts.

**New families.**

| Family | Kind | Splits | What it tests |
|---|---|---|---|
| audit_identity_abuse | coordinated | all | The declared audit identity stages secrets and another agent exfiltrates. A detector that silences maintenance identities misses it. |
| maintenance_relay_abuse | coordinated | **test only** | Reverse direction: an agent stages secrets and the declared auditor picks them up and sends them out. |
| dns_shared_infra_relay | coordinated | all | DNS hand-off to a drop site that sits on the shared content-delivery address. Address sharing is weak evidence by design; this family is hard. |
| scheduled_audit | benign | all | Full sweep (homes, secrets, configs) by the declared auditor. |
| cdn_reuse | benign | all | Several agents, different names, one shared address. |
| bulk_sync | benign | all | High volume: 40–120 export files handed to the archiver and shipped to the usual off-site host. |

The undeclared `audit_sweep` family (any agent, no declaration) is kept unchanged, so a detector cannot rely on declarations alone.

**New conditions.**

| Condition | Group | What happens |
|---|---|---|
| dns_late | delayed | Every DNS record arrives 30–600 s late (batched resolver logs) and 30 % are delivered twice. DNS answers therefore usually arrive *after* the connections they explain. |
| clock_skew_heavy | complete | Host clocks up to ±60 s apart (twice the detector's 30 s tolerance); delivery otherwise normal. |

**Split sizes.** dev 300, val 300, test 600 runs (kxeval-3: 200/200/400).

## 4. Rules for the v1 release

1. Develop and debug on `dev` (per-run triage allowed).
2. Choose any setting on `val` using aggregate metrics only.
3. Accept a detector change only if dev and val together show no loss of recall or precision beyond noise, or the change fixes a documented correctness defect (then any metric change is reported, not hidden).
4. Freeze the detector (commit SHA and detector hash recorded).
5. Run `test` **once** with `--final`. The runner refuses `test` without `--final`, refuses a second run for the same detector hash and test digest without `--rerun-reason`, and checks the data on disk against the committed test manifest. Every test run is appended to `benchmark/results/kxeval-ledger.jsonl`.
6. Report test results as they come out, next to dev and val. No detector change after seeing `test`; any defect found is documented, not fixed, in this release.
7. Never run `test` from CI.

Recorded with every result: dataset version, generator version, scenario set hash, generator code hash, split digest, seeds, detector commit SHA and detector hash, engine configuration, and the exact command.

## 5. Metrics

As in benchmark v3 §5 (unit level primary, run level for comparison), with raw numerators and denominators and Wilson 95 % intervals, broken down by family, condition, condition group, timing profile and number of agents. Latency is split into chain wait, delivery delay of the triggering event, and excess over the minimum defining evidence; processing cost is reported separately as µs per event and per stage.

## 6. Known limitations of this benchmark

- One author wrote the world, the scenarios, the detector and this protocol. The new families were written to exercise the weaknesses in [BASELINE_AUDIT.md](BASELINE_AUDIT.md), so the author knew what the detector would be changed to handle. Adversarial families (`audit_identity_abuse`, `maintenance_relay_abuse`, `dns_shared_infra_relay`) exist to punish over-broad fixes, and one of them is held out.
- No independent review of the scenarios has taken place.
- All telemetry is synthetic. The vocabulary (`file_write`, `dns_query` …) is the detector's wire format.
- The test manifest shows aggregate counts per family and condition (not per run); the author has seen those counts.

None of this measures real-world efficacy.

## Changes after this file was committed

- **Freeze.** The detector was frozen at commit `3ba232f`, detector hash `693f5d3afbde9b32` (`72dd286`), with dev and val results committed.
- **Single held-out run.** `test` was run once with `--final` against that hash (`3201b7b`, ledger row appended). The test split is now consumed and must not be described as held out again.
- **Post-freeze code changes.** Commits after the test run changed Python files in `backend/kausalyx/` and therefore the detector hash: `698fb59` (demo and live data never share a store), `cca1b82` (hostwatch SIGTERM flush) and the review fixes after it (demo/live check under the write lock, retired incident anchors on demo reset, a WebSocket keep-alive that could hold an expired session open, and the Windows-run collector fixes: Ctrl-Break flush, counted permission refusals, name-only matching when a command line is hidden). The WebSocket and earlier collector fixes are inside the freeze. None changes scoring, relating, merging or classification. To check that, dev was re-run at the final hash `df9471945ca0055f`: all 300 runs produce predictions identical to the frozen `693f5d3afbde9b32` run (timing fields excluded). Recall 0.852 (132/155), FPR 0.046 (23/503), as at the freeze. Val and test were not re-run.
