# Kausalyx v1.0 release report (candidate 1.0.0rc1)

> **Update, 2026-12-19 10:17 UTC:** the owner merged PR #2 and then PR #3 into main (merge commit `45fe0f2`). v1.0 is not tagged. The rest of this report is the state at review time.

Date: 2026-12-19. **Status: ready for your review. Not merged and not tagged.** Both wait for your explicit approval.

## Where it is

| Item | Value |
|---|---|
| Branch | `claude/kausalyx-v1` |
| Head | `99c1d07a64c916d5b522600a0053c07888e3f87d` |
| PR | https://github.com/rolsorstart01/Kausalyx/pull/3 (open, mergeable, CI green) |
| Depends on | PR #2, still open at `e27c264`. `e27c264` is an ancestor of the v1 head. Merge PR #2 first. |
| v1 commits | 28 (`28d73b1` to `99c1d07`) |
| Diff against PR #2 head | 130 files. Most of the line count is generated benchmark data and results. The code diff is 64 files, +4,786 / −293. |

## Gates

| Gate | Status |
|---|---|
| A Correctness | Met. D1–D8 fixed. D9 (a weak edge can merge clusters) is deferred to v1.1. |
| B Detection | Met with documented weaknesses. Held-out recall 0.787 (240/305), FPR 0.054 (53/973), all synthetic. |
| C Security | Met. S1–S8 fixed. No token revocation (deferred to v1.1). |
| D Collector | Met with documented limits. Windows: one workstation, non-elevated. Linux: one environment. macOS unsupported. |
| E Product | Met. No automated frontend tests (deferred to v1.1). |
| F Release | Met. |

## What changed in this stabilisation pass

All of these are bug fixes. No features were added and no thresholds were changed.

1. **Codex review fixes (`0c7daed`).**
   - The demo/live store check now runs under the write lock.
   - A demo reset retires incident anchors, so re-runs can't reuse old incident ids.
   - The Reports and Graph pages now page through every incident; a browser check listed all 12,001 test incidents.
   - Each new backend test fails on the old code.
2. **WebSocket expiry (`030448e`).** Found by Windows CI. An early timer wake could keep an expired live session open.
3. **Windows run findings (`b727cfa`).**
   - psutil was missing from the runtime install. CI now checks the runtime install on its own.
   - Ctrl-Break killed hostwatch without its final flush.
   - Permission refusals were skipped silently; they are now counted in the heartbeat.
   - The test tool measured the wrong process, passed a permission check that tested nothing, and exited 0 on FAIL.

After each change to detector code, the dev benchmark was re-run. All 300 runs were identical to the frozen detector each time. The shipped detector hash is `df9471945ca0055f`.

## Windows validation (your PC, 2026-12-19)

The run used your account without elevation (Medium integrity). Your account is in the Administrators group, but that membership is switched off for the run (UAC), so this is not a separate standard-user account.

- **Run 1 at `030448e`: FAIL.** It found the defects listed in item 3 above.
- **Run 2 at `b727cfa`: PASS, 18 of 18, using the runtime install only.**
  - Process, network and file telemetry arrived.
  - Every event was signed and verified.
  - A 36 s outage lost 0 events, and the 4 delivery failures were reported.
  - Health reporting worked.
  - Ctrl-Break stopped hostwatch with exit 0, and it flushed the event created just before the stop.
  - CPU median was 1.6 % of one core, with a peak RSS of 29.6 MB.
  - 25 of 25 system processes refused inspection, and hostwatch counted those refusals.
  - Nothing failed silently.
- Full record: `docs/v1/WINDOWS_VALIDATION.md`.

## Tests, CI, deployment

- Backend: 158 tests pass, plus 1 Windows-only test (it passed on your PC and in Windows CI). Benchmark tooling: 28 pass. The frontend passes type check, lint and build.
- CI run 50453812950 at `99c1d07`: all 8 jobs green. These are guard, backend 3.11 and 3.13, Windows, macOS, benchmark, frontend and docker.
- Compose with an image freshly built from the head:
  - both services are healthy;
  - the app runs as uid 10001 with no capabilities and a read-only root;
  - sign-in works and the UI is served;
  - the session survives a restart;
  - no errors in the log.

## Known limitations (main ones)

- All detection figures are synthetic. Expected agent pipelines are flagged as attacks: ci_artifact_relay was flagged 26 of 29 times.
- DNS-only and shared-infrastructure chains are weak.
- The collector polls rather than receiving events. It doesn't see DNS, and on Windows it reports reads as file opens.
- No token revocation. SQLite, single process.
- Windows was not tested with a separate standard account or under a service wrapper. Linux was not tested on a standard distribution under systemd.

The full list is in `docs/v1/KNOWN_LIMITATIONS.md`.

## Left for you

1. Review and merge PR #2.
2. Review and merge PR #3.
3. Approve the v1.0 tag. That step also sets `__version__ = "1.0.0"` and regenerates `openapi.json`.

The left-over branch `claude/kausalyx-v1-review-fixes` couldn't be deleted from here, because the proxy refuses branch deletes. Its commit is now in PR #3, so it is safe to delete on GitHub.
