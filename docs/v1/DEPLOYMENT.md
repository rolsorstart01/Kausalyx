# Deployment (v1)

Kausalyx has two parts:

- the **server**: API, engine, database and web app, in one process and one container;
- the **host collector** `hostwatch`, which runs on each host where AI agents run, outside any container and outside the agents' processes.

## Server with Docker Compose (recommended)

```bash
cp .env.example .env
# set KX_JWT_SECRET (32+ chars), KX_INGEST_TOKEN, KX_COLLECTOR_KEYS (e.g. hostwatch=<key>)
docker compose up --build -d
```

- The web app is at `http://127.0.0.1:8000`. Compose binds the port to 127.0.0.1 only.
- First-start passwords are in `initial-credentials.txt` inside the `kx-data` volume, unless you set `KX_*_PASSWORD`. Delete the file after first use: `docker compose exec kausalyx rm /data/initial-credentials.txt`.
- Compose refuses to start without `KX_JWT_SECRET`.
- The container runs as uid 10001, with a read-only root filesystem, no capabilities, `no-new-privileges`, no Docker socket, and only `/data` (volume) and `/tmp` (tmpfs) writable. A health check calls `/api/health`. `docker stop` exits cleanly (SIGTERM, 15 s graceful shutdown).
- Mailpit is included as a local test inbox (UI on 127.0.0.1:8025). Nothing leaves the machine. Point `KX_SMTP_HOST` at a real relay to send mail.

Compose was run with the v1 image in the development environment (Docker 29, Compose v5): both services became healthy; the app ran as uid 10001 with CapEff 0 and a read-only root; sign-in worked with the generated password; after `stop` and `start` the data was still there. With `init: true`, `docker compose ps` shows `Exited (143)` after a stop. The log shows a complete graceful shutdown (`Application shutdown complete`); 143 is the init process reporting that the server ended on SIGTERM, not a crash.

What CI checks on every push: the image builds; the running container is uid 10001 with CapEff 0 and a read-only root; a demo incident is created; `docker stop` exits 0; incidents are still there after a restart.

## Reverse proxy and TLS

Expose Kausalyx only through a reverse proxy that terminates TLS. The proxy must:

- forward WebSocket upgrades on `/api/ws`;
- allow request bodies up to `KX_MAX_BODY_BYTES`;
- not log request bodies or the `Authorization` and `X-Kausalyx-Ingest-Token` headers.

Rate limits are per client address as seen by the server. Behind a proxy every client shares the proxy's address, so put rate limiting on the proxy as well.

## Server without Docker

```bash
cd frontend && npm ci && npm run build && cd ..
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
export KX_JWT_SECRET=... KX_INGEST_TOKEN=... KX_COLLECTOR_KEYS=hostwatch=...
uvicorn --factory kausalyx.api:create_app --host 127.0.0.1 --port 8000
```

Python 3.11 to 3.13 are tested in CI. Run it as an unprivileged user.

## Host collector

Install the backend package on the agent host (it needs Python 3.11+ and `psutil`), then:

```bash
export KX_HOSTWATCH_KEY=<same key as hostwatch=... on the server> KX_INGEST_TOKEN=<server's token>
python -m kausalyx.hostwatch --url https://kausalyx.example.internal \
    --agent "research=research_agent.py" --watch /srv/agents/shared
```

- Run it as a normal user, ideally a separate account from the agents, so an agent cannot stop it without extra rights. It needs no root or administrator rights for agents of the same user. See [COLLECTOR.md](COLLECTOR.md) for what it collects on each platform and what was validated.
- It buffers events while the server is unreachable and flushes on SIGTERM, so it is safe under systemd (`KillSignal=SIGTERM`).
- It needs no Docker socket.

### Supported platforms

| Platform | Server | Host collector |
|---|---|---|
| Linux | Supported (Docker image validated in CI) | Supported, validated natively in one environment; see [COLLECTOR.md](COLLECTOR.md) |
| Windows | Tested in CI (Python suite) | Supported, validated on one Windows 11 workstation with a non-elevated token; see [WINDOWS_VALIDATION.md](WINDOWS_VALIDATION.md). Stop it with Ctrl+C or Ctrl+Break; both flush |
| macOS | Not supported in v1 | Not supported in v1 |

## Demo mode

A demo store and a live store are separate. Run demos against their own database, for example:

```bash
KX_MODE=dev KX_DB_PATH=demo/kausalyx.db uvicorn --factory kausalyx.api:create_app
```

Every simulated event is labelled `simulated` and the UI shows a demo banner. A store with live telemetry refuses demo runs, and a demo store refuses live ingest, both with 409.

## Upgrades from v0.x

Back up first (`python -m kausalyx.admin backup --out ...`). Migrations 002–005 run at startup; see [DATABASE_AND_RETENTION.md](DATABASE_AND_RETENTION.md). v0.x incident statuses are mapped to the v1 lifecycle. The default mode is now `secure`: set `KX_JWT_SECRET` and collector keys before upgrading, or start in `KX_MODE=dev` deliberately.
