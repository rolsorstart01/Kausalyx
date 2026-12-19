# Testing (v1)

## Automated suites

| Suite | Command | Result at the v1 candidate |
|---|---|---|
| Backend (engine, API, auth, workflow, storage, collector, analyst, security) | `cd backend && pytest -q` | 158 passed, 1 Windows-only test skipped (Python 3.13, about 31 s) |
| Benchmark tooling (generator determinism, manifests, runner rules such as refusing a second test run) | `cd benchmark && pytest -q` | 28 passed |
| Frontend | `npm ci && npx tsc -b && npx oxlint && npm run build` | Type check, lint and build pass. **There are no frontend unit or end-to-end tests in the repository**; the pages were checked by hand in a browser (Playwright screenshots) during development. |

At the v0.2 baseline there were 113 tests (89 backend, 24 benchmark).

What the backend suite covers that matters most for v1:

- correctness defects D1–D8 from the baseline audit: restart replays arrival order and keeps incident ids; late DNS reconciled; negative gaps; duplicates idempotent across restarts; repeated observations not counted as independent evidence; single-agent progressions not raised as coordinated;
- security findings S1–S8: replay, body limit, WebSocket expiry and caps, bounded rate tables, login timing, append-only audit, isolation TTL and restated target, docs endpoints hidden in secure mode;
- secure and dev modes; signature enforcement; demo and live data kept apart;
- the reconstruction contract: evidence classes, the ten explanation sections, completeness, lifecycle transitions;
- `hostwatch` against a real child process (file write, socket, config change), self-exclusion, the `/proc` fallback for unreadable descriptors, buffering and dropped-event counting;
- the analyst's output checks with a mocked model (15 tests).

## CI (GitHub Actions, `.github/workflows/ci.yml`)

Runs on every push and pull request. Read-only permissions; checkout credentials are not persisted; no repository secrets are used.

| Job | What it does |
|---|---|
| guard | `tools/ci_guard.py`: frozen benchmark files may only be added, never changed; the test ledger is append-only; the diff is scanned for secret patterns |
| backend (3.11, 3.13) | Full backend suite on Ubuntu; OpenAPI drift check against `docs/v1/openapi.json` |
| backend-other-os (Windows, macOS) | Full backend suite on GitHub-hosted Windows Server 2025 and macOS 26 arm64 runners (153 passed, 1 Linux-only test skipped, at `6e4c9d8`) |
| benchmark | Benchmark tooling tests. The dev benchmark runs only on manual dispatch. **The test split is never run in CI.** |
| frontend | `npm ci`, type check, lint, build, and a grep of the built bundle for secret patterns |
| docker | Builds the image and runs it hardened; checks uid 10001, CapEff 0, read-only root, a demo incident, clean `docker stop`, incidents kept after restart |

The latest run on the v1 branch (`cca1b82`, run 50400581923) passed every job.

A passing CI run does not prove that native collection works on Windows or macOS. The other-OS jobs run the Python tests, which start a real child process, but on administrator runner accounts and without a real agent workload.

## Manual and environment validation

| Check | Where | Result |
|---|---|---|
| Native Windows collector run | Owner's Windows 11 workstation, non-elevated | Run 1 failed (psutil missing from the runtime install; Ctrl-Break lost buffered events). After the fixes, run 2 passed 18 of 18 checks. [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md) |
| Native Linux collector run | Development sandbox, unprivileged user, real agent process, secure-mode server | Verified file create, file read, file delete, TCP connect, process exit; 14 s server outage absorbed (5 failed posts, 0 events missing); SIGTERM flush. Two collector bugs found and fixed. See [COLLECTOR.md](COLLECTOR.md). |
| Docker hardening | Locally and in CI | All checks pass |
| Performance profile | `python tools/perf_profile.py` | See [PERFORMANCE.md](PERFORMANCE.md). Found and fixed the WebSocket shutdown stall. |
| Detection | kxeval-4 dev, val and one held-out test run | See [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) |
| Post-freeze identity | Dev re-run at the shipped detector hash `df9471945ca0055f` | 300 of 300 runs identical to the frozen run |

## Not tested

- A standard Linux distribution host (Ubuntu, Debian, RHEL) running the collector under systemd.
- Windows with a separate standard (non-administrator) account, under a service wrapper, or for a long run. One workstation was validated with a non-elevated token: [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md).
- macOS beyond the CI suite.
- Real AI agent frameworks in production, or any real attack. All detection figures are on synthetic telemetry.
- Load beyond a single server process; long-running soak tests (days).
- Browser compatibility beyond Chromium.
