# Kausalyx

**Find the chain behind the signal.** Cross-agent security incident reconstruction for fleets of AI agents.

Each step an agent takes can look harmless on its own: a config read, a file write, a chmod, an outbound request. Single-event monitoring stays quiet. Kausalyx correlates telemetry *across* agents, builds an evidence-backed incident graph, and reconstructs what happened. Every statement it makes is labelled as an observed fact, an inferred relationship, a hypothesis or an unknown.

Kausalyx is not a SIEM, a prompt-injection detector or a chatbot. It does not predict attacks, and it never claims intent. Only a human can confirm an incident.

> **Honesty note.** The demo runs on **simulated telemetry**.
>
> - **Independent benchmark.** A separately written, versioned benchmark (kxeval-3), which never imports the detector into its generator or scorer, puts held-out recall at **0.801** (173/216 coordinated chains) and the false-positive rate at **0.095** (64/672 benign or single-agent cases). It misses about 1 in 5 chains, is weakest on DNS-based chains (0.40–0.50), and flags most benign activity where one actor touches many agents (audit sweeps, shared datasets).
> - **Host collector.** `hostwatch` is real and observes real processes, connections and files, but it is poll-based and cannot see DNS or file reads.
>
> Nothing here shows that Kausalyx detects real-world attacks. See [docs/limitations.md](docs/limitations.md) and [docs/results/v0.2-benchmark-report.md](docs/results/v0.2-benchmark-report.md).

![Incident graph](docs/screenshots/04-graph.png)

## What it does

| Layer | What it is | Where |
|---|---|---|
| Telemetry | Versioned event schema, validation, dedup, timestamp checks, per-source HMAC integrity, sequence-gap detection | `schema.py`, `normalize.py`, `integrity.py` |
| Real collectors | Out-of-process host collector (psutil: process ancestry, connections, file changes, config changes, container lifecycle; signed, sequenced, heartbeats that declare what it cannot see). Also a PEP 578 audit hook for the lab | `hostwatch.py`, `collector.py`, `lab.py` |
| 1. Rules | Deterministic sandbox and policy findings | `policy.py` |
| 2. Anomaly model | Per-role bigram sequence model with train / calibration / validation / test splits | `anomaly.py`, `training.py` |
| Correlation | Ten explainable relationship rules, union-find clusters, scored and placed on an escalation ladder | `correlation.py` |
| Reconstruction | Answers nine questions, each statement tagged with its basis | `reconstruct.py` |
| 3. Analyst | Optional LLM: Ollama, or any OpenAI-compatible server. It sees only the verified reconstruction, with telemetry fenced as untrusted data. Its output is schema-validated and labelled untrusted, and it is rejected if it cites unknown evidence or names an agent outside the incident. A deterministic fallback keeps everything working offline | `analyst.py` |
| Response | Assign, escalate, confirm, notify, and isolation that needs a configured adapter plus a second approver. Hash-chained audit log | `response.py`, `db.py` |
| Alerting | In-app, email (SMTP), webhook. A delivery is reported only as the provider acknowledged it | `alerting.py` |
| Web app | React + Vite + TypeScript, no Tailwind, live over WebSocket | `frontend/` |

The escalation ladder runs: isolated anomaly → related activity → policy violation → suspected coordinated incident → confirmed security incident. The software can reach "suspected" at most. "Confirmed security incident" needs a human with the admin role.

## Quick start (local)

Requirements: Python 3.11+, Node 20+.

```powershell
cd frontend; npm ci; npm run build; cd ..
cd backend; pip install -r requirements-dev.txt
$env:KX_JWT_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
$env:KX_ISOLATION_ADAPTER = "simulated"
python -m uvicorn --factory kausalyx.api:create_app --port 8000
```

Open http://127.0.0.1:8000. On first start, passwords for `admin`, `analyst` and `viewer` are generated and written to `backend/data/initial-credentials.txt`. To choose them yourself, set `KX_ADMIN_PASSWORD` and the matching variables before the first start. Then, in **Command Centre**, pick a scenario and press **Run scenario**.

Every setting is in [.env.example](.env.example). Secrets only come from environment variables; none are hardcoded.

**Security modes.** The default `KX_MODE=secure` refuses to start without `KX_JWT_SECRET`, rejects live events from sources with no key in `KX_COLLECTOR_KEYS`, and refuses replayed timestamps. The built-in demo is unaffected, because simulated scenarios run inside the server. For a quick local try-out, `KX_MODE=dev` is a **less secure development configuration**: it allows a throwaway JWT secret and keeps unsigned live events (stored and shown as UNSIGNED). Every relaxation is logged at startup, recorded in the audit log and listed under Configuration.

### Frontend dev server

```powershell
cd frontend; npm run dev
```

Vite proxies `/api` to port 8000.

## Docker

```powershell
copy .env.example .env   # set KX_JWT_SECRET (32+ chars) and KX_INGEST_TOKEN; Compose refuses to start without the secret
docker compose up --build
```

The app runs on http://127.0.0.1:8000. Set `KX_PORT` to use another port. Mailpit, a local test inbox for email alerts, is at http://127.0.0.1:8025; nothing leaves the machine.

**What the app container gets:**
- runs as uid 10001;
- read-only root filesystem;
- every Linux capability dropped;
- `no-new-privileges`;
- no Docker socket;
- writable only at `/data` (a named volume) and `/tmp` (tmpfs);
- a health check on `/api/health`, and a graceful stop on SIGTERM.

Tested on Docker 29.10.1: health check, persistence across restart, clean stop and zero effective capabilities. The analyst reaches a model server on the host through `host.docker.internal`.

## Real host collector

```powershell
$env:KX_HOSTWATCH_KEY = "<random key>"; $env:KX_INGEST_TOKEN = "<same as server>"
# on the server: KX_COLLECTOR_KEYS=hostwatch=<same key>
python -m kausalyx.hostwatch --url http://127.0.0.1:8000 --agent "planner=planner_agent.py" --agent "coder=coder_agent" --watch C:\agents\work --config C:\agents\sandbox.json
```

Each `--agent name=substring` rule matches a process by name or command line, and child processes inherit the agent. The collector runs outside the agents, signs and sequences every event, and sends a heartbeat that says what it cannot observe. Collector status (reporting, stale or silent, events reported missing, and how many of those later arrived late) is on the Agent Fleet page. In secure mode the collector must sign: without `KX_HOSTWATCH_KEY` and a matching `hostwatch=` entry in `KX_COLLECTOR_KEYS`, its events are rejected.

## Tests, evaluation, lab

```powershell
cd backend
python -m pytest -q                 # 89 tests: API, auth, correlation, analyst failure modes, real host collector, security regression
python -m kausalyx.training         # refit the anomaly baseline
python -m kausalyx.evaluation       # in-repo scenario evaluation -> docs/results/evaluation.md
python -m kausalyx.lab              # real processes + audit-hook collector -> docs/results/lab.json
cd ..\benchmark
python -m pytest -q tests           # 24 tests: benchmark independence, determinism, split separation, scoring definitions
python -m kxeval generate all       # benchmark v3: materialise dev / val / test datasets (deterministic)
python -m kxeval verify all         # check them against the committed manifests
python -m kxeval bench dev          # benchmark v3: detect + score + report, dev split
python -m kxbench.harness dev       # older v2 benchmark, dev split
python -m kxbench.analyst_eval heldout --model llama3.2:latest   # live analyst evaluation (needs Ollama)
```

## Results

**Latest: benchmark v3, held-out test split (2026-12-18).** 400 runs with up to three simultaneous instances each, 21 scenario families (four only in the test split) and nine telemetry conditions. Scored per instance, with each detector run once after freezing. Protocol: [docs/benchmark-v3.md](docs/benchmark-v3.md). Full results: [docs/results/v0.2-benchmark-report.md](docs/results/v0.2-benchmark-report.md). Technical report and reproduction steps: [docs/results/v0.2-technical-report.md](docs/results/v0.2-technical-report.md).

| | Recall | False-positive rate | Precision | F1 | Latency median / p95 |
|---|---|---|---|---|---|
| Kausalyx v0.2 at freeze bd8155b (= v0.1) | 0.801 (173/216) | 0.095 (64/672) | 0.730 | 0.764 | 213 s / 2730 s |
| Original detector (frozen) | 0.602 (130/216) | 0.137 (92/672) | 0.586 | 0.594 | 151 s / 1715 s |
| Single-event baseline | 0.301 | 0.628 | 0.134 | 0.185 | — |

Latency is mostly the attack's own pace. Once a chain's defining evidence has arrived, v0.2 raises within 0 s (median) and 16 s (p95). The original looks faster only because it misses most slow chains. On test, v0.2 changes no detection outcome compared with v0.1: it fixes late-event correlation and makes large clusters about 6× cheaper to process. A later fix that orients every relationship forward in event time was evaluated on dev and val only (one fewer false positive on dev, one fewer detection on val). It was not run on the already-used test split.

**Previous: v2 fresh final split (2026-12-18).** 400 runs on new seeds, including four families never seen during development, with lossy, out-of-order, very late and collector-outage delivery. Run once per detector after freezing. Full write-up: [docs/results/post-validation-report.md](docs/results/post-validation-report.md).

| | Recall | False-positive rate | Precision | F1 | Median latency |
|---|---|---|---|---|---|
| Kausalyx (improved) | 0.814 (118/145) | 0.090 (23/255) | 0.837 | 0.825 | 271 s |
| Original detector (frozen) | 0.593 (86/145) | 0.231 (59/255) | 0.593 | 0.593 | 222 s |
| Single-event baseline | 0.166 | 0.725 | 0.115 | 0.136 | — |

Weak spots: DNS-based coordination (recall 0.47), bulk benign activity such as audit sweeps (about half flagged), slower detection than the original (p95 38 min), and lossy telemetry (recall about 0.7). Everything is synthetic and written by one author.

**Original held-out result, kept for the record** (300 runs, original detector): recall 0.775 (79/102), FPR 0.116 (23/198), median latency 207 s. See [docs/results/benchmark-report.md](docs/results/benchmark-report.md).

The older in-repo evaluation ([docs/results/evaluation.md](docs/results/evaluation.md)) uses scenarios written alongside the detector. Its near-perfect scores show the logic works as designed, not that it generalises.

## Docs

- [Architecture](docs/architecture.md)
- [Correlation algorithm](docs/correlation.md)
- [Model training and evaluation](docs/model.md)
- [Threat model](docs/threat-model.md)
- [Benchmark v3 protocol](docs/benchmark-v3.md), [v0.2 benchmark report](docs/results/v0.2-benchmark-report.md), [v0.2 technical report](docs/results/v0.2-technical-report.md), [roadmap after v0.2](docs/roadmap-v0.3.md)
- [Post-validation report](docs/results/post-validation-report.md) (all deliverables of the second round)
- [Independent benchmark report](docs/results/benchmark-report.md) and analyst evaluations [v1](docs/results/analyst-evaluation.md), [v2](docs/results/analyst-evaluation-v2.md)
- [Known limitations](docs/limitations.md)
- [Test results](docs/test-results.md)
- [Devpost description](docs/devpost.md) and [demo script](docs/demo-script.md)
- Screenshots: [docs/screenshots/](docs/screenshots/)
