# Judge site

A self-contained review page for Kausalyx v1.0 (candidate `1.0.0rc1`, built against `99c1d07`). Open `index.html` in a browser. It works offline and makes no network requests.

| File | What it is |
|---|---|
| `index.html` | Light and dark themes (follows the system setting, with a toggle). Project overview, release timeline, architecture, verified synthetic benchmarks and their limitations, Windows caveat, benign demo walkthrough |
| `demo-run.json` | Raw API output from the two simulator runs shown on the page (development mode, throwaway database, all data SIMULATED) |
| `SPEC_AND_VIDEO_PLAN.md` | Spec sheet of the page and a shot list for a demo video |

Every figure on the page is copied from `docs/v1/BENCHMARK_RESULTS.md`, `WINDOWS_VALIDATION.md`, `ARCHITECTURE.md` and `KNOWN_LIMITATIONS.md`. All detection figures are synthetic and are not a measure of real-world detection.
