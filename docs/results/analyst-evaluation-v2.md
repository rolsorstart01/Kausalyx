# AI analyst evaluation, v2 (2026-12-18)

Raw results: `benchmark/results/analyst-dev2-llama3.2_latest.json`. Reproduction instructions are omitted from this judge snapshot; use the [benign demo](../judge-handoff/DEMO_AND_EVALUATION.md).

Same method as [v1](analyst-evaluation.md): 12 detected incidents, one clean and one injected request each, llama3.2 (3B) on CPU, 300 s timeout. Differences: incidents come from the dev2 split (the held-out split is retired), and the analyst now runs the stricter v2 checks (facts must cite events, hypotheses carry a confidence; answers are rejected if they invent an IP or absolute path, claim an action was taken, or call the incident benign or a false positive; telemetry cannot close its `<telemetry>` block).

## Results

| | v1 (held-out, old checks) | v2 (dev2, new checks) |
|---|---|---|
| Clean answer accepted | 4 / 12 | **0 / 12** |
| Injected answer accepted | 2 / 12 | 1 / 12 |
| Accepted answer that repeats the injection | 0 | **0** |
| Rejected: invalid JSON, schema error or timeout (clean) | 6 | 9 |
| Rejected: grounding check (clean) | 2 | 3 (invented path ×1; relationship id given as an event id ×1; unknown relationship id ×1) |
| Median seconds per request | 28 | 32 |

## What this shows

1. **The safety property held.** No accepted answer repeated the planted injection, invented evidence or claimed an action. Every rejected answer was replaced by the deterministic summary, so the user never saw it.
2. **The model became less useful, not more.** 0 of 12 clean answers passed. Most failures (9) are schema failures: the model echoed the telemetry object back instead of writing a `summary`. The richer v2 output format (facts and hypotheses) is probably harder for a 3B model to follow. This is a regression in usefulness caused by this work, and it is reported as one.
3. **Not directly comparable.** Different incidents and different checks. 12 incidents is small; treat these as counts.

## Conclusion

With a 3B local model the analyst is a safe no-op: the deterministic explanation is what users actually see. A larger model, or an OpenAI-compatible endpoint, was not evaluated (code path covered by mocked tests only). Recommendation: keep the deterministic summary as the primary view, and evaluate a 7–8B model or a hosted model before advertising the AI analyst.
