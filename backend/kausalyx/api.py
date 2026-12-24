"""FastAPI application: authenticated REST API, WebSocket live stream and the built web app."""

from __future__ import annotations

import asyncio
import hmac
import json
import sqlite3
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import __version__, auth, simulator
from .alerting import LEVELS
from .config import Settings
from .correlation import EngineConfig
from .policy import SandboxPolicy
from .reports import executive_report, technical_report
from .response import WorkflowError
from .service import Service, StoreMixError

log = logging.getLogger("kausalyx.api")
EVAL_DIR = Path(__file__).resolve().parents[2] / "docs" / "results"


# ------------------------------------------------------------------ request models
class Login(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class IngestBody(BaseModel):
    events: list[dict[str, Any]] = Field(max_length=5000)
    format: Literal["native", "docker"] = "native"


class StatusBody(BaseModel):
    # "confirmed" is set through POST /api/incidents/{id}/confirm (admin, verification note)
    status: Literal["new", "investigating", "benign", "resolved", "reopened"]
    note: str = Field(default="", max_length=1000)


class AssignBody(BaseModel):
    assignee: str = Field(max_length=64)


class EscalateBody(BaseModel):
    severity: Literal["informational", "low", "medium", "high", "critical"]
    note: str = Field(default="", max_length=500)


class ConfirmBody(BaseModel):
    verification: str = Field(min_length=20, max_length=1000)


class IsolationBody(BaseModel):
    workload_id: str = Field(max_length=128)
    reason: str = Field(min_length=5, max_length=500)


class DecisionBody(BaseModel):
    approve: bool
    # v1: an approval must restate the workload being isolated, so an approver cannot approve the wrong request
    workload_id: str | None = Field(default=None, max_length=128)


class NotifyBody(BaseModel):
    destination_id: str | None = None


class DemoBody(BaseModel):
    scenario: str = "coordinated_relay_file"
    seed: int = Field(default=7, ge=0, le=1_000_000)
    speed: float = Field(default=60.0, ge=1.0, le=2000.0)
    reset: bool = True


class RetentionBody(BaseModel):
    days: float = Field(ge=1, le=3650)


class UserBody(BaseModel):
    username: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,31}$")
    role: Literal["viewer", "analyst", "admin"]
    password: str = Field(min_length=10, max_length=256)
    email: str | None = Field(default=None, max_length=200)


class DeleteSelfBody(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Destination(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{2,32}$")
    channel: Literal["inapp", "email", "webhook"]
    target: str = Field(max_length=500)
    audience: Literal["engineer", "manager"] = "engineer"
    min_severity: Literal["informational", "low", "medium", "high", "critical"] = "high"
    enabled: bool = True


RATE_TABLE_MAX = 10_000


def rate_window(table: dict[str, deque[float]], key: str, span: float = 60.0) -> deque[float]:
    """The key's hits within `span` seconds. v1: tables are bounded; past RATE_TABLE_MAX keys, idle keys are dropped
    and then the oldest-inserted ones, so a flood of distinct addresses or user names cannot grow memory without
    limit (the cost is forgetting some throttling state under such a flood)."""
    now = time.time()
    if len(table) > RATE_TABLE_MAX:
        for k in [k for k, q in table.items() if not q or q[-1] < now - span]:
            del table[k]
        while len(table) > RATE_TABLE_MAX:
            del table[next(iter(table))]
    q = table[key]
    while q and q[0] < now - span:
        q.popleft()
    return q


class BodyLimit:
    """v1: refuse request bodies above `limit` bytes with 413, before they are parsed.

    Pure ASGI. A declared Content-Length above the limit is refused up front. Otherwise the body is read here
    (counting, so a chunked or under-declared body cannot pass the limit) and handed on in one message; at most
    `limit` bytes are ever buffered."""

    def __init__(self, app: Any, limit: int) -> None:
        self.app, self.limit = app, limit

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope.get("method") not in ("POST", "PUT", "PATCH"):
            return await self.app(scope, receive, send)
        msg = f"request body larger than {self.limit} bytes (KX_MAX_BODY_BYTES)"
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None and not declared.isdigit():
            return await self._reject(send, 400, "invalid content-length")
        if declared is not None and int(declared) > self.limit:
            return await self._reject(send, 413, msg)
        body = bytearray()
        while True:
            m = await receive()
            if m["type"] == "http.disconnect":
                return
            body += m.get("body", b"")
            if len(body) > self.limit:
                return await self._reject(send, 413, msg)
            if not m.get("more_body"):
                break
        done = False

        async def replay() -> dict:
            nonlocal done
            if not done:
                done = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(send: Any, status: int, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


# ------------------------------------------------------------------ app factory
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    state: dict[str, Any] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # noqa: ANN202
        svc = Service(settings)
        auth.bootstrap_users(svc.db, svc.data_dir)
        svc.db.audit("system", "startup", None, {"mode": settings.mode, "warnings": settings.security_warnings})
        for w in settings.security_warnings:
            log.warning("security: %s", w)
        state["svc"] = svc
        svc.hub.bind(asyncio.get_running_loop())
        worker = asyncio.create_task(svc.notification_worker())
        yield
        worker.cancel()
        if svc.demo_task:
            svc.demo_task.cancel()

    secure = settings.mode == "secure"
    # v1: interactive API docs are off in secure mode; the OpenAPI document is exported with kausalyx.admin openapi
    app = FastAPI(title="Kausalyx", version=__version__, lifespan=lifespan,
                  docs_url=None if secure else "/api/docs", redoc_url=None,
                  openapi_url=None if secure else "/api/openapi.json")

    @app.exception_handler(sqlite3.OperationalError)
    async def storage_error(request: Request, exc: sqlite3.OperationalError) -> JSONResponse:
        # disk full, locked or unreadable database: say so without echoing SQL or paths
        log.error("storage error on %s: %s", request.url.path, exc)
        return JSONResponse({"detail": "storage unavailable; the request was not stored"}, status_code=503)
    app.add_middleware(BodyLimit, limit=settings.max_body_bytes)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["authorization", "content-type"])

    @app.middleware("http")
    async def headers(request: Request, call_next):  # noqa: ANN001, ANN202
        resp = await call_next(request)
        resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                             "Referrer-Policy": "no-referrer",
                             "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                        "connect-src 'self' ws: wss:; img-src 'self' data:; "
                                                        "object-src 'none'; form-action 'self'; "
                                                        "frame-ancestors 'none'; base-uri 'self'",
                             # browsers ignore HSTS over plain HTTP, so local http://127.0.0.1 use is unaffected;
                             # behind an HTTPS proxy it keeps browsers on HTTPS for a year
                             "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
                             "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
                             "Cross-Origin-Opener-Policy": "same-origin"})
        return resp

    def svc() -> Service:
        return state["svc"]

    def user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(401, "missing bearer token")
        try:
            claims = auth.decode_token(authorization[7:], settings.jwt_secret)
        except Exception:  # noqa: BLE001 - any decode problem is a 401
            raise HTTPException(401, "invalid or expired token") from None
        row = svc().db.one("SELECT username, role FROM users WHERE username=?", (claims["sub"],))
        if not row:
            raise HTTPException(401, "user no longer exists")
        return row

    def need(role: str):  # noqa: ANN202
        def dep(u: dict[str, Any] = Depends(user)) -> dict[str, Any]:
            if not auth.role_at_least(u["role"], role):
                raise HTTPException(403, f"requires role {role}")
            return u
        return dep

    r_viewer, r_analyst, r_admin = need("viewer"), need("analyst"), need("admin")
    failures: dict[str, deque[float]] = defaultdict(deque)
    ingest_hits: dict[str, deque[float]] = defaultdict(deque)
    analyst_hits: dict[str, deque[float]] = defaultdict(deque)
    # user name -> time.monotonic() of its erasure; live WebSocket sessions opened before that close themselves
    erased_at: dict[str, float] = {}

    def analyst_quota(username: str) -> None:
        """Per-user limit on language-model calls (analyst runs and technical reports). The deterministic
        fallback is cheap and is not limited. In-memory, so it resets on restart and is per process."""
        if not settings.analyst_model:
            return
        hits = rate_window(analyst_hits, username)
        if len(hits) >= settings.analyst_rate_per_min:
            raise HTTPException(429, "analyst rate limit reached; wait a minute (KX_ANALYST_RATE_PER_MIN)")
        hits.append(time.time())


    # -------------------------------------------------------------- auth
    @app.post("/api/auth/login")
    def login(body: Login, request: Request) -> dict[str, Any]:
        ip = request.client.host if request.client else "?"
        # Throttle per address and per account, so spreading guesses over many addresses does not help.
        buckets = [rate_window(failures, f"ip:{ip}"), rate_window(failures, f"user:{body.username.lower()}")]
        if len(buckets[0]) >= 5 or len(buckets[1]) >= 10:
            raise HTTPException(429, "too many failed attempts; wait a minute")
        row = svc().db.one("SELECT * FROM users WHERE username=?", (body.username,))
        if not row:
            auth.burn_password_check(body.password)
        if not row or not auth.check_password(body.password, row["pw_hash"]):
            for f in buckets:
                f.append(time.time())
            svc().db.audit(body.username, "login_failed", None, {"ip": ip})
            raise HTTPException(401, "invalid credentials")
        svc().db.audit(row["username"], "login", None, {"ip": ip})
        return {"token": auth.issue_token(row["username"], row["role"], settings.jwt_secret, settings.token_ttl_s),
                "user": {"username": row["username"], "role": row["role"]}}

    @app.get("/api/auth/me")
    def me(u: dict[str, Any] = Depends(r_viewer)) -> dict[str, Any]:
        return u

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "mode": settings.mode}

    # -------------------------------------------------------------- ingest
    @app.post("/api/ingest")
    def ingest(body: IngestBody, request: Request,
               x_kausalyx_ingest_token: str | None = Header(default=None)) -> dict[str, Any]:
        ip = request.client.host if request.client else "?"
        hits = rate_window(ingest_hits, ip)
        if len(hits) >= settings.ingest_rate_per_min:
            raise HTTPException(429, "ingest rate limit exceeded; batch events or slow down")
        hits.append(time.time())
        # Collectors authenticate with a shared ingest token; events may additionally be HMAC-signed per source.
        if not settings.ingest_token or not x_kausalyx_ingest_token or not hmac.compare_digest(
                settings.ingest_token, x_kausalyx_ingest_token):
            raise HTTPException(401, "invalid ingest token")
        if svc().store_holds(simulated=True):
            # v1: demo and live data never share a store, so a simulated chain can never be read as a real one
            raise HTTPException(409, "this event store holds simulated demo data; live telemetry is refused until "
                                     "an operator empties it (python -m kausalyx.admin clear-demo) or the collector "
                                     "is pointed at a separate instance")
        try:
            return svc().ingest(body.events, body.format, simulated=False)
        except StoreMixError as exc:
            raise HTTPException(409, str(exc)) from None

    # -------------------------------------------------------------- read views
    @app.get("/api/overview")
    def overview(_: Any = Depends(r_viewer)) -> dict[str, Any]:
        return svc().overview()

    @app.get("/api/agents")
    def agents(_: Any = Depends(r_viewer)) -> list[dict[str, Any]]:
        return svc().agents()

    @app.get("/api/events")
    def events(agent: str | None = None, category: str | None = None, min_severity: str | None = None,
               notable: bool | None = None, q: str | None = Query(default=None, max_length=100),
               limit: int = Query(default=200, ge=1, le=1000), before: float | None = None,
               before_seq: int | None = None, after: float | None = None,
               _: Any = Depends(r_viewer)) -> list[dict[str, Any]]:
        """Newest first. Page with before=<ts of the last row> and before_seq=<its arrival> so events that share a
        timestamp are not skipped; after= bounds the time range from below."""
        return svc().events(agent, category, min_severity, notable, q, limit, before, before_seq, after)

    @app.get("/api/incidents")
    def incidents(status: str | None = Query(default=None, max_length=20), limit: int = Query(default=500, ge=1, le=5000),
                  offset: int = Query(default=0, ge=0), _: Any = Depends(r_viewer)) -> list[dict[str, Any]]:
        rows = svc().incidents()
        if status:
            rows = [r for r in rows if r["status"] == status]
        return rows[offset:offset + limit]

    def _found(fn, *a):  # noqa: ANN001, ANN202
        try:
            return fn(*a)
        except KeyError:
            raise HTTPException(404, "incident not found") from None

    @app.get("/api/incidents/{iid}")
    def incident(iid: str, _: Any = Depends(r_viewer)) -> dict[str, Any]:
        s = svc()
        inc = _found(s._inc, iid)
        return {"incident": s.incident_summary(inc), "workflow": s.workflow.ensure(iid),
                "reconstruction": s.reconstruction(iid),
                "notifications": s.db.all("SELECT id, channel, destination, audience, created_at, status, "
                                          "provider_response, delivered_at FROM notifications WHERE incident_id=? "
                                          "ORDER BY created_at DESC", (iid,)),
                "isolation_requests": s.db.all("SELECT * FROM isolation_requests WHERE incident_id=? "
                                               "ORDER BY requested_at DESC", (iid,)),
                "audit": s.db.all("SELECT seq, ts, actor, action, detail FROM audit_log WHERE target=? ORDER BY seq",
                                  (iid,))}

    @app.get("/api/incidents/{iid}/graph")
    def graph(iid: str, _: Any = Depends(r_viewer)) -> dict[str, Any]:
        return _found(svc().graph, iid)

    @app.post("/api/incidents/{iid}/analyst")
    async def analyst(iid: str, u: dict[str, Any] = Depends(r_analyst)) -> dict[str, Any]:
        _found(svc()._inc, iid)
        analyst_quota(u["username"])
        out = await asyncio.to_thread(svc().analyst, iid)
        svc().db.audit(u["username"], "analyst_run", iid, {"provider": out["provider"], "status": out["status"]})
        return out

    @app.get("/api/incidents/{iid}/report", response_class=PlainTextResponse)
    async def report(iid: str, kind: Literal["technical", "executive"] = "technical",
                     u: dict[str, Any] = Depends(r_viewer)) -> str:
        s = svc()
        _found(s._inc, iid)
        inc, recon = s.incident_row(iid), s.reconstruction(iid)
        s.db.audit(u["username"], f"report_{kind}", iid)
        if kind == "executive":
            return executive_report(inc, recon)
        analyst_quota(u["username"])
        return technical_report(inc, recon, await asyncio.to_thread(s.analyst, iid))

    # -------------------------------------------------------------- response actions
    def _act(fn, *a):  # noqa: ANN001, ANN202
        try:
            out = fn(*a)
        except WorkflowError as exc:
            raise HTTPException(409, str(exc)) from None
        svc().hub.publish({"type": "workflow", "incident_id": a[0] if a else None})
        return out

    @app.post("/api/incidents/{iid}/status")
    def set_status(iid: str, body: StatusBody, u: dict[str, Any] = Depends(r_analyst)) -> dict[str, Any]:
        _found(svc()._inc, iid)
        return _act(svc().workflow.set_status, iid, u["username"], body.status, body.note)

    @app.get("/api/incidents/{iid}/history")
    def status_history(iid: str, u: dict[str, Any] = Depends(r_viewer)) -> list[dict[str, Any]]:
        _found(svc()._inc, iid)
        return svc().workflow.history(iid)

    @app.post("/api/incidents/{iid}/assign")
    def assign(iid: str, body: AssignBody, u: dict[str, Any] = Depends(r_analyst)) -> dict[str, Any]:
        _found(svc()._inc, iid)
        return _act(svc().workflow.assign, iid, u["username"], body.assignee)

    @app.post("/api/incidents/{iid}/escalate")
    def escalate(iid: str, body: EscalateBody, u: dict[str, Any] = Depends(r_analyst)) -> dict[str, Any]:
        _found(svc()._inc, iid)
        out = _act(svc().workflow.escalate, iid, u["username"], body.severity, body.note)
        svc().enqueue_notification(iid, f"escalated to {body.severity} by {u['username']}")
        return out

    @app.post("/api/incidents/{iid}/confirm")
    def confirm(iid: str, body: ConfirmBody, u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        _found(svc()._inc, iid)
        out = _act(svc().workflow.confirm, iid, u["username"], body.verification)
        svc().pipeline.mark_confirmed(iid)
        return out

    @app.post("/api/incidents/{iid}/notify")
    async def notify(iid: str, body: NotifyBody, u: dict[str, Any] = Depends(r_analyst)) -> list[dict[str, Any]]:
        _found(svc()._inc, iid)
        recs = await asyncio.to_thread(svc().notify, iid, f"manual notification by {u['username']}", body.destination_id)
        svc().db.audit(u["username"], "notify", iid, [{"id": r["id"], "status": r["status"]} for r in recs])
        return [{k: v for k, v in r.items() if k != "payload"} for r in recs]

    @app.post("/api/incidents/{iid}/isolation")
    def request_isolation(iid: str, body: IsolationBody, u: dict[str, Any] = Depends(r_analyst)) -> dict[str, Any]:
        inc = _found(svc()._inc, iid)
        workloads = {svc().pipeline.engine.events[e].event.workload_id for e in inc.event_ids}
        if body.workload_id not in workloads:
            raise HTTPException(400, "workload is not part of this incident")
        return _act(svc().workflow.request_isolation, iid, u["username"], body.workload_id, body.reason)

    @app.post("/api/isolation/{rid}/decision")
    def decide(rid: str, body: DecisionBody, u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        s = svc()
        req = s.db.one("SELECT * FROM isolation_requests WHERE id=?", (rid,))
        if not req:
            raise HTTPException(404, "unknown request")
        evs = [se.event for se in s.pipeline.engine.events.values() if se.event.workload_id == req["workload_id"]]
        simulated = bool(evs) and all(e.simulated for e in evs)
        inc = s.pipeline.incidents.get(req["incident_id"])
        still_involved = inc is not None and any(
            s.pipeline.engine.events[e].event.workload_id == req["workload_id"] for e in inc.event_ids
            if e in s.pipeline.engine.events)
        try:
            out = s.workflow.decide_isolation(rid, u["username"], body.approve, simulated,
                                              restated=body.workload_id, still_involved=still_involved)
        except WorkflowError as exc:
            raise HTTPException(409, str(exc)) from None
        s.hub.publish({"type": "workflow", "incident_id": req["incident_id"]})
        return out

    @app.get("/api/collectors")
    def collectors(_: Any = Depends(r_viewer)) -> list[dict[str, Any]]:
        return svc().collector_health()

    # -------------------------------------------------------------- configuration
    @app.get("/api/config")
    def get_config(u: dict[str, Any] = Depends(r_viewer)) -> dict[str, Any]:
        s = svc()
        return {
            "policies": s.db.get_config("policies", []), "engine": s.db.get_config("engine", {}),
            "destinations": s.db.get_config("destinations", []),
            "sources": [{"source": k, "signing": "hmac-sha256"} for k in sorted(settings.collector_keys)],
            "ingest_token_configured": bool(settings.ingest_token),
            "mode": settings.mode, "require_signatures": settings.require_signatures,
            "security_warnings": settings.security_warnings,
            "isolation_adapter": s.workflow.adapter.name, "analyst_model": settings.analyst_model,
            "smtp_configured": bool(settings.smtp_host), "levels": LEVELS,
            "detection_rules": DETECTION_RULES,
        }

    @app.put("/api/config/policies")
    def put_policies(body: list[dict[str, Any]], u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        try:
            [SandboxPolicy.from_dict(p) for p in body]
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(400, f"invalid policy: {exc}") from None
        svc().db.set_config("policies", body)
        svc().db.audit(u["username"], "config_policies", None, body)
        svc().rebuild()
        return {"ok": True}

    @app.put("/api/config/engine")
    def put_engine(body: dict[str, float], u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        try:
            cfg = EngineConfig.from_dict(body)
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from None
        if not (60 <= cfg.window_s <= 86400 and 0 < cfg.min_edge < 1 and 0 < cfg.suspect_score <= 1
                and 0 <= cfg.late_tolerance_s <= 86400):  # bounds index memory kept for late events
            raise HTTPException(400, "values out of range")
        from dataclasses import asdict
        svc().db.set_config("engine", asdict(cfg))
        svc().db.audit(u["username"], "config_engine", None, asdict(cfg))
        svc().rebuild()
        return {"ok": True}

    @app.put("/api/config/destinations")
    def put_destinations(body: list[Destination], u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        for d in body:
            if d.channel == "webhook" and not d.target.startswith(("http://", "https://")):
                raise HTTPException(400, f"{d.id}: webhook target must be an http(s) URL")
            if d.channel == "email" and "@" not in d.target:
                raise HTTPException(400, f"{d.id}: email target must be an address")
        svc().db.set_config("destinations", [d.model_dump() for d in body])
        svc().db.audit(u["username"], "config_destinations", None, [d.model_dump() for d in body])
        return {"ok": True}

    # -------------------------------------------------------------- data management (admin, v1)
    @app.post("/api/admin/backup")
    def admin_backup(u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        dest = svc().data_dir / "backups" / f"kausalyx-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.db"
        out = svc().backup(dest, u["username"])
        return {"file": dest.name, **out}  # the server path is not echoed

    @app.post("/api/admin/retention")
    def admin_retention(body: RetentionBody, u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        out = svc().apply_retention(body.days, u["username"])
        svc().hub.publish({"type": "reset"})
        return out

    @app.get("/api/users")
    def users(_: Any = Depends(r_admin)) -> list[dict[str, Any]]:
        return svc().db.all("SELECT username, role, email, created_at FROM users ORDER BY username")

    @app.post("/api/users")
    def add_user(body: UserBody, u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        try:
            auth.create_user(svc().db, body.username, body.role, body.password, body.email)
        except ValueError as exc:  # our own validation messages
            raise HTTPException(400, str(exc)) from None
        except sqlite3.IntegrityError:  # never echo database errors to the client
            raise HTTPException(409, "user already exists") from None
        svc().db.audit(u["username"], "user_created", body.username, {"role": body.role})
        return {"ok": True}

    @app.put("/api/users/{name}/role")
    def set_role(name: str, body: dict[str, str], u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        role = body.get("role", "")
        if role not in auth.ROLES:
            raise HTTPException(400, "bad role")
        if name == u["username"]:
            raise HTTPException(409, "you cannot change your own role")
        svc().db.execute("UPDATE users SET role=? WHERE username=?", (role, name))
        svc().db.audit(u["username"], "user_role", name, {"role": role})
        return {"ok": True}

    # ---------------------------------------------------------- account data export and erasure
    # Hidden from the OpenAPI document so docs/v1/openapi.json stays in step until it is regenerated
    # (python -m kausalyx.admin openapi --out ../docs/v1/openapi.json).
    def _account_export(name: str) -> dict[str, Any]:
        db = svc().db
        acct = db.one("SELECT username, role, email, created_at FROM users WHERE username=?", (name,))
        if not acct:
            raise HTTPException(404, "unknown user")
        return {
            "exported_at": time.time(), "format": "kausalyx-account-export/1", "account": acct,
            "audit_entries": db.all("SELECT seq, ts, actor, action, target, detail FROM audit_log "
                                    "WHERE actor=? OR target=? ORDER BY seq", (name, name)),
            "status_changes": db.all("SELECT incident_id, from_status, to_status, at, note "
                                     "FROM incident_status_history WHERE actor=? ORDER BY id", (name,)),
            "assigned_incidents": db.all("SELECT id, status, updated_at FROM incidents WHERE assignee=?", (name,)),
            "isolation_requests": db.all("SELECT * FROM isolation_requests WHERE requested_by=? OR decided_by=? "
                                         "ORDER BY requested_at", (name, name)),
        }

    def _erase_account(name: str, actor: str) -> dict[str, Any]:
        """Hard-delete the account row (password hash, e-mail, role) and clear incident assignments. Entries in
        the append-only audit log and status history keep the user name, because they are the security record
        of who did what; that retention is stated in the privacy policy."""
        db = svc().db
        with db.lock:
            row = db.one("SELECT role FROM users WHERE username=?", (name,))
            if not row:
                raise HTTPException(404, "unknown user")
            if row["role"] == "admin" and (db.one("SELECT COUNT(*) n FROM users WHERE role='admin'") or {}).get("n", 0) <= 1:
                raise HTTPException(409, "the last admin account cannot be deleted; create another admin first")
            db.execute("DELETE FROM users WHERE username=?", (name,))
            db.execute("UPDATE incidents SET assignee=NULL WHERE assignee=?", (name,))
            db.audit(actor, "user_deleted", name, {"role": row["role"]})
            erased_at[name] = time.monotonic()
        return {"ok": True, "deleted": name}

    @app.get("/api/auth/me/export", include_in_schema=False)
    def export_me(u: dict[str, Any] = Depends(r_viewer)) -> JSONResponse:
        svc().db.audit(u["username"], "account_export", u["username"])
        return JSONResponse(_account_export(u["username"]),
                            headers={"Content-Disposition": 'attachment; filename="kausalyx-account.json"',
                                     "Cache-Control": "no-store"})

    @app.post("/api/auth/me/delete", include_in_schema=False)
    def delete_me(body: DeleteSelfBody, u: dict[str, Any] = Depends(r_viewer)) -> dict[str, Any]:
        row = svc().db.one("SELECT pw_hash FROM users WHERE username=?", (u["username"],))
        if not row or not auth.check_password(body.password, row["pw_hash"]):
            raise HTTPException(403, "password is incorrect")
        return _erase_account(u["username"], u["username"])

    @app.get("/api/users/{name}/export", include_in_schema=False)
    def export_user(name: str, u: dict[str, Any] = Depends(r_admin)) -> JSONResponse:
        out = _account_export(name)
        svc().db.audit(u["username"], "account_export", name)
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    @app.delete("/api/users/{name}", include_in_schema=False)
    def delete_user(name: str, u: dict[str, Any] = Depends(r_admin)) -> dict[str, Any]:
        if name == u["username"]:
            raise HTTPException(409, "use Configuration > Your account to delete your own account")
        return _erase_account(name, u["username"])

    @app.get("/api/audit")
    def audit(_: Any = Depends(r_admin), limit: int = Query(default=200, le=2000)) -> dict[str, Any]:
        ok, broken = svc().db.verify_audit_chain()
        return {"chain_valid": ok, "broken_at": broken,
                "entries": svc().db.all("SELECT * FROM audit_log ORDER BY seq DESC LIMIT ?", (limit,))}

    # -------------------------------------------------------------- model / evaluation / demo
    @app.get("/api/model")
    def model(_: Any = Depends(r_viewer)) -> dict[str, Any]:
        tr = Path(__file__).parent / "data" / "training_report.json"
        ev = EVAL_DIR / "evaluation.json"
        return {"training": json.loads(tr.read_text()) if tr.exists() else None,
                "evaluation": json.loads(ev.read_text()) if ev.exists() else None}

    @app.get("/api/demo/scenarios")
    def scenarios(_: Any = Depends(r_viewer)) -> list[str]:
        return simulator.SCENARIOS

    @app.post("/api/demo/run")
    async def demo(body: DemoBody, u: dict[str, Any] = Depends(r_analyst)) -> dict[str, Any]:
        s = svc()
        if body.scenario not in simulator.SCENARIOS:
            raise HTTPException(400, "unknown scenario")
        if s.demo_state.get("running"):
            raise HTTPException(409, "a demo is already running")
        if s.store_holds(simulated=False):
            raise HTTPException(409, "this event store holds live telemetry; demos (and demo resets) run only on a "
                                     "store without live events. Use a separate instance with its own KX_DB_PATH.")
        if body.reset:
            if u["role"] != "admin":
                raise HTTPException(403, "only an admin can reset the event store")
            try:
                s.reset(u["username"])
            except StoreMixError as exc:
                raise HTTPException(409, str(exc)) from None
        s.demo_task = asyncio.create_task(s.run_demo(body.scenario, body.seed, body.speed, u["username"]))
        return {"started": True}

    # -------------------------------------------------------------- websocket
    @app.websocket("/api/ws")
    async def ws(socket: WebSocket) -> None:
        # The token arrives as the first message, so it never lands in URLs, proxy logs or browser history.
        await socket.accept()
        try:
            first = json.loads(await asyncio.wait_for(socket.receive_text(), timeout=5))
            if not isinstance(first, dict) or not isinstance(first.get("token"), str):
                raise ValueError("first message must be {\"token\": \"...\"}")
            claims = auth.decode_token(first["token"], settings.jwt_secret)
            authed_at = time.monotonic()  # taken before the lookup, so an erasure racing it still counts
            if not svc().db.one("SELECT 1 FROM users WHERE username=?", (claims.get("sub"),)):
                raise ValueError("user no longer exists")
        except Exception:  # noqa: BLE001 - timeout, bad JSON or bad token all end the same way
            await socket.close(code=4401, reason="authentication required")
            return
        sub = svc().hub.subscribe()
        if sub is None:
            await socket.close(code=1013, reason="too many live connections; try again later")
            return
        expires = float(claims.get("exp", time.time() + settings.token_ttl_s))
        recv: asyncio.Future | None = None
        try:
            # tells the client where the stream starts; after a reconnect it reloads state from the REST API
            await socket.send_text(json.dumps({"type": "hello", "seq": svc().hub.seq}))
            while True:
                if erased_at.get(claims.get("sub"), -1.0) >= authed_at:
                    await socket.close(code=4401, reason="account deleted")
                    return
                left = expires - time.time()
                if left <= 0:
                    await socket.close(code=4401, reason="token expired; sign in again")
                    return
                if sub.queue.empty() and sub.lagged.is_set():
                    await socket.close(code=4409, reason="client fell behind; reload state")
                    return
                # wait for an update, the client going away (or the server shutting down), or the keep-alive tick;
                # without watching receive() a vanished client held its handler open until the next send
                if recv is None:
                    recv = asyncio.ensure_future(socket.receive())
                get = asyncio.ensure_future(sub.queue.get())
                done, _ = await asyncio.wait({get, recv}, timeout=min(left, 15.0), return_when=asyncio.FIRST_COMPLETED)
                if recv in done:
                    get.cancel()
                    if recv.result().get("type") == "websocket.disconnect":
                        return
                    recv = None  # clients have nothing to say after the token; ignore and keep listening
                    continue
                if get not in done:
                    get.cancel()
                    # keep-alive only when the 15 s tick ended the wait. When the token's expiry ended it, loop: the
                    # top closes the socket, or waits out the rest if the timer woke early (Windows timers can fire
                    # ~15 ms early; a ping sent then kept an expired session open, seen in the Windows CI run)
                    if left > 15.0:
                        await socket.send_text(json.dumps({"type": "ping", "seq": svc().hub.seq}))
                    continue
                if erased_at.get(claims.get("sub"), -1.0) >= authed_at:  # deleted while waiting: send nothing more
                    await socket.close(code=4401, reason="account deleted")
                    return
                await socket.send_text(json.dumps(get.result(), default=str))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            if recv is not None:
                recv.cancel()
            svc().hub.unsubscribe(sub)

    # -------------------------------------------------------------- static web app
    static = Path(settings.static_dir)
    if not static.is_absolute():
        static = (Path.cwd() / static).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):  # noqa: ANN202
        if path.startswith("api/"):
            return JSONResponse({"detail": "not found"}, 404)
        f = (static / path).resolve()
        if path and f.is_file() and static in f.parents:
            return FileResponse(f)
        index = static / "index.html"
        if index.exists():
            return FileResponse(index)
        return JSONResponse({"detail": "web app not built; run `npm run build` in frontend/"}, 404)

    return app


DETECTION_RULES = [
    {"id": "integrity", "layer": "deterministic", "description": "HMAC signature present but invalid for the source key"},
    {"id": "telemetry_gap", "layer": "deterministic", "description": "Per-collector sequence numbers skip values"},
    {"id": "collector_silent", "layer": "deterministic", "description": "A collector stops reporting while others continue"},
    {"id": "policy_violation", "layer": "deterministic", "description": "Event's expected policy is deny but the action was not blocked"},
    {"id": "sandbox_boundary", "layer": "deterministic", "description": "Read/write/egress/tool outside the sandbox policy"},
    {"id": "behavioural_anomaly", "layer": "model", "description": "Per-role sequence model percentile at or above the validated threshold"},
    {"id": "novel_resource_family", "layer": "model", "description": "Resource family never used by the agent's role in the baseline"},
    {"id": "data_handoff", "layer": "correlation", "description": "Agent B reads what agent A wrote (observed)"},
    {"id": "credential_reuse", "layer": "correlation", "description": "Same credential used by different agents (observed)"},
    {"id": "permission_enables", "layer": "correlation", "description": "Permission change followed by access to that resource (observed)"},
    {"id": "dns_resolution", "layer": "correlation", "description": "Connection to an IP another event resolved (observed)"},
    {"id": "process_lineage", "layer": "correlation", "description": "Parent/child process on the same host (observed)"},
    {"id": "shared_endpoint", "layer": "correlation", "description": "Different agents contact the same rare endpoint (observed)"},
    {"id": "shared_resource", "layer": "correlation", "description": "Different agents touch the same rare resource (observed)"},
    {"id": "followed", "layer": "correlation", "description": "Same agent's next notable event (observed order)"},
    {"id": "colocated_novel_activity", "layer": "correlation", "description": "Novel activity in the same resource family (inferred)"},
    {"id": "sequence_similarity", "layer": "correlation", "description": "Agents run similar unusual action sequences (inferred)"},
]

