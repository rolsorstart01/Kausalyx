# Configuration (v1)

All configuration is by environment variable. [.env.example](../../.env.example) lists every variable with placeholders. Never commit `.env`.

## Server

| Variable | Default | Meaning |
|---|---|---|
| `KX_MODE` | `secure` | `secure` or `dev`. See [SECURITY_MODEL.md](SECURITY_MODEL.md). Any other value stops startup. |
| `KX_JWT_SECRET` | none | 32+ characters. Required in secure mode. Generate with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `KX_TOKEN_TTL_S` | `28800` | Session length in seconds. Live connections close when it passes. |
| `KX_ADMIN_PASSWORD`, `KX_ANALYST_PASSWORD`, `KX_VIEWER_PASSWORD` | generated | First-start passwords (10+ characters). Generated ones are written once to `initial-credentials.txt`. |
| `KX_DB_PATH` | `data/kausalyx.db` | SQLite file. The folder must be writable. |
| `KX_STATIC_DIR` | `../frontend/dist` | Built web app the API serves |
| `KX_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed origins for the development server. Not needed when the API serves the app. |

## Ingest and integrity

| Variable | Default | Meaning |
|---|---|---|
| `KX_INGEST_TOKEN` | empty | Token for `POST /api/ingest`. Empty disables ingest. |
| `KX_COLLECTOR_KEYS` | empty | `source=key,source2=key2`. HMAC key per collector source; the key is used as given (its bytes). |
| `KX_REQUIRE_SIGNATURES` | on in secure, off in dev | `1` rejects live events from sources without a key |
| `KX_MAX_EVENT_AGE_S` | `604800` | Older live events are refused. `0` disables. |
| `KX_MAX_BODY_BYTES` | `8388608` | Larger request bodies get 413 |
| `KX_INGEST_RATE_PER_MIN` | `600` | Ingest requests per minute per client address |
| `KX_ALLOW_FUTURE_TIMESTAMPS` | `0` | Dev-mode testing switch; refused in secure mode |

## Response and notifications

| Variable | Default | Meaning |
|---|---|---|
| `KX_ISOLATION_ADAPTER` | `none` | `none`, `simulated` or `lab` |
| `KX_ISOLATION_REQUEST_TTL_S` | `3600` | Pending isolation requests expire after this |
| `KX_SMTP_HOST`, `KX_SMTP_PORT`, `KX_SMTP_FROM` | empty, `1025`, `kausalyx@localhost` | Email. Empty host records notifications as `not_configured`. |
| `KX_WEBHOOK_SECRET` | empty | HMAC key for signing outgoing webhook bodies |

## AI analyst (optional)

| Variable | Default | Meaning |
|---|---|---|
| `KX_ANALYST_MODEL` | empty | Model name. Empty means the deterministic summary only. |
| `KX_ANALYST_API` | `ollama` | `ollama` or `openai` (any OpenAI-compatible `/v1` server) |
| `KX_OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama server |
| `KX_ANALYST_URL`, `KX_ANALYST_API_KEY` | empty | OpenAI-compatible server and key. The key is never returned by the API. |
| `KX_ANALYST_TIMEOUT_S` | `90` | Request timeout |

## Host collector (`hostwatch`)

| Variable | Meaning |
|---|---|
| `KX_HOSTWATCH_KEY` | Signing key. Add `hostwatch=<same key>` to the server's `KX_COLLECTOR_KEYS`. |
| `KX_INGEST_TOKEN` | Same value as the server's |

Command-line options are described in [COLLECTOR.md](COLLECTOR.md).

## Docker Compose

| Variable | Default | Meaning |
|---|---|---|
| `KX_PORT` | `8000` | Host port, bound to 127.0.0.1 |
| `KX_MAILPIT_PORT` | `8025` | Local mail catcher UI |
| `KX_OLLAMA_URL_DOCKER` | `http://host.docker.internal:11434` | Model server as seen from the container |

## Engine settings

Thresholds are stored in the database and changed by an admin under Configuration (`PUT /api/config/engine`). Each change is audited. The shipped defaults are the frozen detector settings evaluated in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md); results for any other setting are not covered by that evaluation.

`KX_BOOTSTRAP_USERS` is read by the configuration but not used in v1. Do not rely on it.
