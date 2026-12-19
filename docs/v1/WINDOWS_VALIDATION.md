# Windows collector validation (2026-12-19)

Two runs of `tools/win_validate.py` on the owner's workstation. The tool starts a secure-mode server and `hostwatch` on 127.0.0.1 as the current user, drives a test agent, stops the server for a while, stops the collector, and records what actually arrived. All figures below are measured; none is estimated.

## Machine and account

| Item | Value |
|---|---|
| OS | Windows 11, build 26200 (Python reports `Windows-10-10.0.26200-SP0`) |
| Python | 3.11.15 in a fresh venv |
| Account | The owner's own account, **not elevated**: Medium integrity. `IsUserAnAdmin()` false. BUILTIN\Administrators is "Group used for deny only" (UAC-filtered token). |
| Install | Run 2: runtime requirements only (`pip install -r backend/requirements.txt`) |

**What this does and does not show.** The collector ran with a non-elevated token, which has the access rights of a standard user. The Windows account itself is an administrator account under UAC. A separate standard (non-administrator) Windows account was not tested.

## Run 1 at `030448e`: FAIL

| Finding | Kind | Fix (`b727cfa`) |
|---|---|---|
| The documented runtime install could not start hostwatch: `ModuleNotFoundError: psutil`. psutil was only in `requirements-dev.txt`, which CI used, so CI hid the gap. | Release-blocking defect | psutil moved to `requirements.txt`. CI now checks that the runtime install alone imports the server and the collector. |
| Ctrl-Break killed hostwatch immediately (exit `0xC000013A`). Events buffered at stop were lost. | Release-blocking defect | A SIGBREAK handler stops the loop and flushes. New Windows-only test. |
| Inspections refused for permissions were skipped silently. | Silent failure | Refusals are counted in the heartbeat (`counters.denied`). A process whose command line is hidden still matches name rules, and its start is reported. |
| The tool measured the venv launcher (4.2 MB), not the interpreter. Its permission check passed without finding anything to test. It exited 0 on FAIL. | Test tool gaps | All three fixed. A check that finds nothing to test now fails. The FAIL path exiting 1 was confirmed separately. |

Delivery, reconnection, process, network and file telemetry, signatures and health reporting passed in run 1.

## Run 2 at `b727cfa`: PASS (18 of 18, exit code 0)

| Check | Result |
|---|---|
| Runs without administrator rights | Not elevated, Medium integrity |
| Collector startup | Started in 4.0 s |
| Process telemetry | `process_start`, `process_exit` |
| Network telemetry | `net_connect` to the local test listener |
| File telemetry | `file_create`, `file_delete`; `file_open` for a file held open (read and write mode is not known on Windows) |
| Delivery and integrity | Every event `verified` (HMAC) |
| Reconnection | Server stopped during agent activity (36 s outage window). 6 buffered events delivered after restart. 4 delivery failures reported in the heartbeat. 0 events missing. |
| Health reporting | Collector `reporting`, `reconnect_state: delivering`, queue depth 0, capabilities declared |
| Shutdown | Ctrl-Break: exit 0 in 0.1 s. An event created 1.4 s before the stop arrived. |
| Resource use (the interpreter, pid behind the venv launcher) | Over 52 samples: CPU median 1.6 %, peak 26.6 % of one core (16-core machine). Peak RSS 29.6 MB. |
| Permission failures | 25 of 25 system processes probed refused `open_files` and `cmdline`. hostwatch pointed at one (Registry) ran 15 polls, counted 16 refusals, exited 0, and kept sending heartbeats. |
| Silent failures | None found: hostwatch stderr empty, no server errors or 4xx/5xx responses, no processes left running |

`tests/test_hostwatch.py` with the runtime install plus pytest gave 6 passed and 1 skipped (the Linux-only `/proc` test). The 6 include the Ctrl-Break test.

## Remaining limitations

- On Windows psutil reads connections from a system-wide table, so `net_connections` worked even for system processes. The network side of the permission probe therefore says nothing about access control.
- Firewall prompts could not be observed remotely. Only 127.0.0.1 is used.
- File reads are reported as `file_open` (mode unknown). DNS is not observed. Short-lived processes between polls are missed. See [COLLECTOR.md](COLLECTOR.md).
- One workstation, one account type (a non-elevated admin token), no long soak run, no Windows service wrapper.
