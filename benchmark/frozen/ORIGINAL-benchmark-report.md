# Independent benchmark report

Run on 2026-12-17. Raw files are in `benchmark/results/`, every run is listed in `benchmark/results/ledger.jsonl`, and the protocol in `benchmark/PROTOCOL.md` was written before the held-out run.

## Short version

On 300 held-out runs from a generator that the detector never imports, using attack families that were never used during development:

| | Recall | False-positive rate | Precision |
|---|---|---|---|
| **Kausalyx** | **0.775** (79/102), 95% CI 0.68–0.85 | **0.116** (23/198), 95% CI 0.08–0.17 | 0.775 |
| Single-event baseline (same model, no correlation) | 0.186 (19/102), CI 0.12–0.27 | 0.717 (142/198), CI 0.65–0.78 | 0.118 |

Kausalyx finds about 4 times as many coordinated chains as single-event alerting does, at about one sixth of the false-positive rate. It is not perfect:

- **About 1 in 4 coordinated chains is missed.**
- **About 1 in 4 benign look-alike runs raises a false incident.** Normal traffic never does (0/75).

The 95% CIs are Wilson intervals at run level.

## How to reproduce

```powershell
cd benchmark
python -m pytest -q tests                                 # generator independence checks
python -m kxbench.harness dev --note "your note"          # dev split, run as often as you like
python -m kxbench.harness heldout --note "re-run: why"    # held-out; reported next to the first run, never instead of it
python -m kxbench.misses results/heldout-<hash>.json     # why each missed chain was missed
```

Seeds are fixed (dev 1–60, held-out 100000–100299). Each result file stores the detector source hash and the generator hash. The held-out result above has detector hash `5dd7325c06ba88e3`.

## What makes it independent, and what doesn't

- **Independent:**
  - `kxbench/generator.py` was written separately from the detector and never imports `kausalyx` (a test checks this).
  - Each run builds a new fleet with random agent names, roles, hosts, paths, endpoints and credentials.
  - The detector retrains its baseline on that fleet's own attack-free warm-up traffic, and it never sees labels.
  - Nine attack and benign families exist only in the held-out split.
  - Delivery is clean, lossy (10% dropped), out of order (25% delayed by up to 5 minutes), or both, with clock skew and duplicates.
- **Not independent:**
  - The same author (Claude, in this build) wrote the generator and the detector, so shared blind spots are likely.
  - The telemetry is synthetic.
  - These numbers measure the logic against a second, separately written model of agent attacks. They are not a measure of real attackers.

## Development history (dev split, 60 runs)

| Detector | Change | Recall | FPR |
|---|---|---|---|
| `47c1f540` | as shipped in phase 1 | 1.00 | 0.375 |
| `1bb3079f` | chmod counts as privilege only for exec/setuid/world-write; DNS that resolves to private IPs is internal | 1.00 | 0.225 |
| `5dd7325c` | handoff, permission and lineage links ordered by event time; relationship confidence bands | 1.00 | 0.225 |

The dev split exposed a high false-positive rate, which these fixes reduced. The held-out split was then run once, on `5dd7325c`. Nothing has been tuned since.

## Held-out results by family

**Coordinated (positives)**

| Family | Runs | Recall | Median latency (s) | Held-out only? |
|---|---|---|---|---|
| fan_out | 10 | 1.00 | 115 | yes |
| four_agent_chain | 10 | 1.00 (agent recall 0.9) | 379 | yes |
| permission_relay | 16 | 0.94 | 181 | |
| process_spawn | 11 | 0.82 | 47 | yes |
| file_relay | 19 | 0.79 | 235 | |
| credential_relay | 13 | 0.69 | 357 | |
| dns_rendezvous | 13 | 0.62 | 310 | yes |
| **slow_relay** | 10 | **0.30** | 550 | yes |

**Negatives**

| Family | Kind | Runs | FPR |
|---|---|---|---|
| none | normal | 75 | 0.00 |
| new_agent_onboarding | benign | 22 | 0.00 |
| key_rotation | benign | 15 | 0.07 |
| **endpoint_burst** | benign | 14 | **0.36** |
| **audit_sweep** | benign | 11 | **0.36** |
| **config_rollout** | benign | 15 | **0.73** |
| lone_exfil | single agent | 29 | 0.03 |
| lone_privesc | single agent | 17 | 0.06 |

**By delivery condition**

| Condition | Recall | FPR |
|---|---|---|
| clean | 0.74 | 0.16 |
| lossy | 0.75 | 0.06 |
| out_of_order | 0.81 | 0.19 |
| lossy + out_of_order | 0.79 | 0.06 |

Lossy and out-of-order delivery did not reduce recall. Differences between conditions are within noise at these sample sizes (about 75 runs each).

**When Kausalyx does detect a chain** (median over detected runs):
- event recall and precision 1.0;
- agent recall 1.0;
- edge precision 1.0.

It includes the true first event in 57% of detections. Median latency from the first attack event is 207 s, against a median attack span of 194 s. In other words, the incident usually crosses the threshold near the end of the chain, not at its start.

## Why the 23 misses happened

From `python -m kxbench.misses` (saved in `benchmark/results/heldout-5dd7325c06ba88e3-misses.txt`):

| Cause | Runs |
|---|---|
| The cross-agent link was never inferred, so the chain stayed split into one-agent clusters | 9 (5 of them slow_relay) |
| Fewer than 3 kill-chain stages appeared in order inside the best cluster | 14 |

In every missed run some attack events were still clustered, so they appear in the event stream and graph, but no cluster was raised as a coordinated incident. Two known weaknesses explain this:

1. **The handoff time window.** Links are only inferred inside a fixed window, so a chain paced slower than that window (slow_relay) is cut into pieces.
2. **Strict stage ordering.** The progression score counts the longest run of stages in kill-chain order. Chains that skip a stage, or whose stages the generator orders differently (for example dns_rendezvous goes discovery then egress), fall short of 3.

Both could be fixed, for example with a lineage-aware window and a "distinct stages" progression. Any such fix would have to be validated on new held-out seeds, because these seeds have now been seen.

## Why the 23 false positives happened

21 of the 23 come from benign look-alikes that really are multi-agent and multi-stage:
- a config rollout touches config, then restarts services on several agents;
- an audit sweep reads widely, then writes a report;
- an endpoint burst connects to many new endpoints.

The detector has no notion of an approved change window or ticket, so it cannot tell these from an attack. Two false positives come from single-agent misbehaviour joining unrelated activity.

## Analyst evaluation

See [analyst-evaluation.md](analyst-evaluation.md).
