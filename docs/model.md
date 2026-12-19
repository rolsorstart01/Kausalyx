# Model training and evaluation

Kausalyx has three intelligence layers. Only layer 2 is trained.

## Layer 1: deterministic rules (`policy.py`)

Sandbox policies (allowed paths, egress allow-lists, sensitive path patterns) produce `policy_violation` and `sandbox_boundary` findings. Integrity problems produce `integrity`, `telemetry_gap` and `collector_silent` findings. These are observed facts; nothing about them is learned.

## Layer 2: behavioural sequence model (`anomaly.py`, `training.py`)

**Model.** Each event becomes a token `category:event_type:resource_class`. For each agent role, the model learns

```
P(token | prev, role) = 0.6·bigram + 0.3·role unigram + 0.1·global unigram   (additive smoothing α = 0.5)
```

The raw score is −log P. A held-out normal calibration set turns raw scores into a percentile in [0, 1], so thresholds mean the same thing for every role. The baseline also records how many roles normally touch each resource. The correlation engine uses that as **rarity**.

The model is small on purpose. Each score traces back to a token and its probability, and it trains in seconds on a laptop.

**Data splits** (all synthetic, generated deterministically from seeds):

| Split | Seeds | Use | Events |
|---|---|---|---|
| train | 0–2 (2 h of normal fleet each) | fit probabilities | 11,505 |
| calibration | 10 (normal only) | raw score → percentile | 3,889 |
| validation | 500–509, all 12 scenarios | choose the threshold, once | 115,758 (510 injected) |
| test | 1000–1009 (event level), 1000–1049 (run level) | report only; never used for fitting or tuning | — |

**Threshold selection on validation** (injected events are positives):

| Percentile threshold | Precision | Recall | F1 |
|---|---|---|---|
| 0.95 | 0.074 | 0.878 | 0.136 |
| 0.99 | 0.284 | 0.878 | 0.429 |
| 0.995 | 0.402 | 0.878 | 0.551 |
| 0.999 | 0.671 | 0.878 | 0.761 |
| **1.0** | 0.936 | 0.867 | **0.900** |

A threshold of 1.0 means "scores higher than every calibration event", that is, outside anything seen in normal behaviour.

**Test result** (seeds 1000–1009, event level): precision 0.946, recall 0.888, F1 0.916.

The anomaly model is a *feature* of the correlation engine, not the detector. The engine uses a looser cut (`notable_anomaly` = 0.995) to decide which events may anchor relationships. Correlation then removes most of the false positives that this looser cut lets in.

Reproduce:

```powershell
cd backend
python -m kausalyx.training     # writes kausalyx/data/baseline.json and training_report.json
```

## Layer 3: analyst (`analyst.py`)

An optional local LM (any Ollama model, set with `KX_ANALYST_MODEL`) reads an *already correlated* reconstruction and returns a fixed JSON schema: summary, connections, gaps, questions. The safety limits are enforced in code:

- The output must parse into a pydantic model with bounded field lengths.
- Every cited event id and relationship id must exist in the cluster. If any does not, the whole answer is rejected, so the model cannot invent telemetry.
- The model has no tools. It cannot ingest events or take actions.
- The API and UI always label its output **untrusted**.
- With no model configured or reachable, a deterministic analyst returns the same schema, so the product works fully offline.

The analyst was not evaluated with a real LM in this build. Only the deterministic fallback and the validation and rejection path are covered by tests.

## Run-level evaluation (`evaluation.py`)

See [test-results.md](test-results.md).
