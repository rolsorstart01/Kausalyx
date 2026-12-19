# Benchmark v3 (kxeval): design and protocol

Written 2026-12-18, **before any run on the `test` split**. Any later change to this file is listed at the bottom with a date and a reason.

kxeval lives in `benchmark/kxeval/`. It replaces neither the v1/v2 benchmark (`benchmark/kxbench/`) nor its frozen results. Those stay as they are and can still be reproduced.

## 1. Why a v3

The v2 benchmark (`kxbench`) is deterministic and never imports the detector, but it has five weaknesses:

1. **Runner and scorer were one module.** `kxbench/harness.py` drove the detector and scored it in the same function. Ground truth came from the generator, so the detector never graded itself, but nothing structural stopped scoring code from reading detector internals.
2. **One scenario per run.** Each run held at most one injected scenario, and every metric was run-level. Simultaneous unrelated incidents could not be represented, and a run with an incident anywhere counted as a false positive.
3. **No validation split.** There were only development splits (`dev`, `dev2`) and one-shot final splits (`heldout`, `final2`), so a threshold could only be chosen on development data. Both final splits have now been used once per detector and cannot serve as fresh held-out data again.
4. **Latency could not be decomposed.** "Raised minus first attack event" mixes the time the attack takes to unfold, telemetry delay and detector delay. v2 reported an event-time split, but it had no detector-independent definition of when the evidence was *available*.
5. **Datasets were not materialised.** Runs were regenerated in memory each time. Per-record digests existed, but there was no manifest to verify a dataset against.

## 2. Layers

| Layer | Module | Sees | Never sees |
|---|---|---|---|
| World and background activity | `kxeval/world.py` | – | detector, labels |
| Scenario definitions (versioned) | `kxeval/scenarios.py` | world | detector |
| Event generation and ground truth | `kxeval/events.py` | world, scenarios | detector |
| Datasets: materialisation and manifests | `kxeval/datasets.py` | events | detector |
| Detector runner | `kxeval/detect.py` | stream files only | truth files |
| Scorer | `kxeval/score.py` | truth files, predictions | detector, runner, streams |
| Reports | `kxeval/report.py` | metrics | detector |

`benchmark/tests/test_kxeval.py` enforces these import rules with AST checks: only `detect.py` imports `kausalyx`, and the scorer never imports the runner. The CLI loads the runner only for `detect` and `bench`.

**Ground truth does not depend on the detector.** Each scenario recipe tags its own defining steps: the two ends of a cross-agent link it creates (`link:<id>:out` / `link:<id>:in`) and the steps that give the chain consequence (`impact`). Whether an instance is a positive comes from its family label alone. The *minimum defining evidence* time is the earliest delivery time at which one cross-agent link (both ends) and an impact at or after the link's receiving end have all been delivered. It is computed from those tags alone. An instance whose minimum evidence was never delivered is marked `observable = false`.

The v3 world model and scenario recipes were written from scratch. They do not reuse the v2 role set, workflows, paths or attack scripts.

## 3. Scenario families (scenario set 3.0.0)

| Kind | Families (✱ = held-out only, test split) | Label |
|---|---|---|
| Coordinated (positive) | staged_exfil (2–4 agents), credential_handoff (2–3), script_drop_exec, dns_staging, lineage_pivot, fanout_exec (3–5), partial_chain, beacon_then_relay, ✱ dns_tunnel_relay, ✱ long_relay (4–5) | malicious, multi-agent |
| Single agent | solo_exfil, solo_privesc | malicious, one agent. A negative for the cross-agent question; reported separately |
| Benign look-alike | config_rollout (sometimes in waves), audit_sweep, shared_dataset (shared resources), backup_handoff, deploy_identity, key_rotation, status_probe_burst (DNS look-alike), ✱ ci_artifact_relay, ✱ ir_sweep | negative |

**Timing profiles** (gap between agents): fast 1–10 s, normal 20–300 s, slow 8–20 min, very slow 25–50 min.

**Run composition.** About 20 % of runs have no injected activity. The rest hold 1 instance (65 %), 2 instances (25 %) or 3 instances (10 %), placed independently in time. Each instance prefers agents that the run's other instances do not use.

**Telemetry conditions** (one per run; every condition except `clean` adds ±20 s of clock skew per host):

| Condition | Group | What happens |
|---|---|---|
| clean | complete | nothing |
| duplicates | complete | 5 % of events delivered twice |
| lossy | missing | 10 % dropped (collector sequence gaps visible) |
| collector_outage | missing | one host's collector is dark for 10–25 min |
| dns_blind | missing | no DNS telemetry at all, as with the real host collector; DNS events are not numbered either |
| key_step_missing | missing | one defining step of every instance is lost |
| out_of_order | delayed | 25 % delayed by 5–300 s |
| late_heavy | delayed | 40 % delayed by 5–900 s |
| host_lag | delayed | one host's whole stream arrives 60–240 s late |

## 4. Splits and leakage controls

| Split | Runs | RNG namespace | Use |
|---|---|---|---|
| dev | 200 | `kxeval3:dev:<seed>` | development and debugging; run and triage any number of times |
| val | 200 | `kxeval3:val:<seed>` | threshold and configuration selection; aggregate metrics only |
| test | 400 | `kxeval3:test:<seed>` | final held-out evaluation; run once per frozen detector |

- **No shared runs.** Each split has its own RNG namespace. `python -m kxeval verify` also checks that no stream digest appears in two splits.
- **Held-out families.** dns_tunnel_relay, long_relay, ci_artifact_relay and ir_sweep are generated only for `test`.
- **Test manifest.** `benchmark/datasets/kxeval-3/test.manifest.json` lists per-run digests only, with no family or condition per run.
- **Runner guard.** The runner refuses `test` without `--final`, refuses engine overrides on `test`, refuses a second `test` run for the same detector hash without `--rerun-reason`, and appends every `test` run to `benchmark/results/kxeval-ledger.jsonl`.
- **No per-run triage on test.** Reports list missed and flagged runs for `dev` only.
- **Hidden injection.** Event ids are assigned in true-time order after injection, so an id range never reveals which events were injected. The stream contains no family names, labels or tags; a test checks this.

**Remaining limitations, stated plainly:**
- The generator, scenarios, detector and this protocol have one author. The held-out families were written alongside the others and before any test run, but the author knows what kinds of scenario exist.
- All telemetry is synthetic.
- The background model is simpler than real agent fleets.

None of this measures real-world efficacy.

## 5. Metrics and denominators

The definitions are printed in every report (`score.py` docstring).

- **Positive unit:** one coordinated instance.
- **Negative unit:** one benign instance, one single-agent instance, or the background of one run (each run has exactly one background unit).
- **TP / FN:** a positive unit with / without a matching predicted incident. A predicted incident matches if it contains at least one delivered event of the instance. A strict variant also requires events of two or more of the instance's agents.
- **FP / TN:** a negative unit with / without a predicted incident attributed to it. Each predicted incident is attributed to a coordinated instance if it matches one; otherwise to a benign or single-agent instance it matches; otherwise to background.
- **Rates:**
  - recall = TP / (TP + FN)
  - precision = TP / (TP + FP)
  - F1 = 2TP / (2TP + FP + FN)
  - FPR = FP / (FP + TN)
  - FDR = FP / (TP + FP)
  - incident precision = incidents attributed to a coordinated instance / all incidents
- **Run-level figures (v2-compatible).** A positive run contains a coordinated instance. An FP is a negative run with any incident.
- **Latency** (TP units, delivery clock): raised − first event, split into chain wait, delivery delay of the triggering event, and excess over the minimum defining evidence.
- **Statistics:** nearest-rank median, p90 and p95; Wilson 95 % intervals.

## 6. Procedure for this release (v0.2)

1. Run dev and val for the v0.1 detector (`450a722d`, `main` before this work) and for each candidate change.
2. Accept a detector change only if dev and val show no loss of recall or precision, or if the change is output-identical (checked with `tools/equivalence_check.py`).
3. Freeze the v0.2 detector. The freeze is commit `bd8155b` (detector hash `2da3b0ae88f69320`). A tag `detector-freeze-v0.2` was created locally, but its push was refused, so it does not exist on the remote; the ledger note that names it refers to that commit.
4. Run `test` once each for v0.1, v0.2 and the original frozen detector (`benchmark/frozen`). Report all three as they come out. Make no detector change after seeing `test`; any bug found is reported, not fixed, in this release.

## Changes after the first test run

**2026-12-18, temporal-direction fix (requested in review of PR #2).**
- *What changed:* the correlation engine now orients every relationship by event time. Before, a late-arriving event could be linked as the *target* of a partner that happened after it. Such edges got full strength, because a negative time gap was not decayed. A DNS answer given after a connection could also "explain" that connection.
- *Detector hash:* `2da3b0ae88f69320` → `a3892b4cf2c1fe8c`.
- *Evaluation:* dev and val only. **The test split was not re-run**, because it is already consumed. The test figures in the v0.2 reports describe the freeze commit `bd8155b`, not this fix.
- Outcomes are in [results/v0.2-benchmark-report.md](results/v0.2-benchmark-report.md#change-after-the-test-run-temporal-direction-fix).
