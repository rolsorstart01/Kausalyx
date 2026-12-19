# Safe demo and evaluation

Use a **fresh, separate demo database** on a machine you control. These instructions are for Windows PowerShell, Python 3.11+ and Node 20+. Package installation requires network access; the running demo needs no host collector, live telemetry, real containment, external service or attack reproduction. This judge snapshot derives from candidate commit `99c1d07a64c916d5b522600a0053c07888e3f87d`; its documented exclusions mean it is not byte-for-byte identical. See [JUDGE_SNAPSHOT.md](../../JUDGE_SNAPSHOT.md).

## Fresh local setup

From the root of an authorized checkout at the candidate commit:

```powershell
Get-Content .\JUDGE_SNAPSHOT.md  # source commit and snapshot differences
cd frontend
npm ci
npm run build
cd ..\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$demoDir = Join-Path (Get-Location) ('judge-demo-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $demoDir | Out-Null
$env:KX_DB_PATH = Join-Path $demoDir 'demo.db'
$env:KX_JWT_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
$env:KX_MODE = 'secure'
$env:KX_ISOLATION_ADAPTER = 'none'
python -m uvicorn --factory kausalyx.api:create_app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. On the first start, generated credentials are in `initial-credentials.txt` inside the newly created `backend\judge-demo-<unique-id>` directory; use the admin credential to sign in. Keep this file and the JWT secret private, and remove the credential file after use. Stop with Ctrl-C. If port 8000 is occupied, choose another local port. To repeat from a clean state, use a new empty demo directory/database; never clear or reuse a live database.

## Benign demonstration

1. In **Command Centre**, select `benign_coincidence` and run the scenario. It uses simulated events representing two agents reading the same dataset.
2. Observe the results and demo/simulated labeling. In the 19 December run, the API reported two injected simulated events, zero conventional alerts and **no Kausalyx incidents** for this scenario. This single example is not a general false-positive measurement.

## Evaluation record

The demonstration above is limited to benign simulated sample events. To assess prior benchmark results without generating or replaying additional scenarios, read [TIMELINE.md](TIMELINE.md) and the linked reports. Do **not** rerun the already-consumed kxeval-4 test as though it were fresh. No independent real-world efficacy evaluation is claimed.

## Checks recorded 19 December 2026

At `99c1d07`, on this Windows machine: fresh runtime-only install/import passed; backend **158 passed, 1 skipped** (Linux-only `/proc` test); benchmark tools **28 passed**; frontend clean install, lint and production build passed (lint: 3 warnings, 0 errors). A local secure-mode HTTP run returned health 200, served the built UI, accepted login, rejected an unauthenticated incidents request, and completed the benign scenario above. A separate previously executed synthetic scenario produced one incident across three agents, a graph with 53 edges and a report labeled simulated; it is not included in the reproduction instructions. These are local checks, not a new CI run.

Docker Compose was **not rerun locally** because the Docker daemon was unavailable. PR #3 displayed 16 successful checks, and the earlier release documentation reports a successful fresh Compose check; those are separate prior evidence, not this local verification. No automated frontend end-to-end suite or separate standard-user Windows validation was established.
