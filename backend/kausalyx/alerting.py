"""Alerting: in-app, email (SMTP) and webhook notifications.

Delivery status is only ever what the provider told us:
  * in-app      -> `stored` once the row is written (Kausalyx is the provider)
  * email       -> `accepted_by_smtp` when the SMTP server accepts every recipient
                   (that is acceptance by the relay, not proof of inbox delivery)
  * webhook     -> `delivered` only on an HTTP 2xx response from the receiver
Anything else is `failed` (with the provider's response) or `not_configured`.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import smtplib
import time
import uuid
from email.message import EmailMessage
from typing import Any

import httpx

from .db import Database
from .schema import Severity

LEVELS = ["informational", "low", "medium", "high", "critical"]


def level_at_least(level: str, minimum: str) -> bool:
    return LEVELS.index(level) >= LEVELS.index(minimum)


def alert_payload(inc: dict[str, Any], recon: dict[str, Any]) -> dict[str, Any]:
    """The fields every alert carries (engineer audience gets them all)."""
    first = recon["first_suspicious_event"]
    return {
        "incident_id": inc["id"],
        "severity": recon["severity"],
        "classification": recon["classification"],
        "first_observed": recon["timeline"][0]["ts"] if recon["timeline"] else None,
        "first_suspicious_event": first["event_id"] if first else None,
        "affected_agents": [a["agent_id"] for a in recon["agents"]],
        "nature": recon["summary"],
        "stages": recon["stages"],
        "evidence": {
            "event_ids": [t["event_id"] for t in recon["timeline"]][:25],
            "relationships": [{"id": r["id"], "rule": r["rule"], "basis": r["basis"]} for r in recon["relationships"]][:25],
        },
        "response_status": inc.get("status", "open"),
        "simulated": recon["simulated"],
    }


def manager_text(inc: dict[str, Any], recon: dict[str, Any]) -> str:
    sim = "[SIMULATED DATA] " if recon["simulated"] else ""
    agents = ", ".join(a["agent_id"] for a in recon["agents"])
    return (f"{sim}Kausalyx {recon['severity'].upper()} - {inc['id']}: "
            f"{recon['classification'].replace('_', ' ')} involving {len(recon['agents'])} agent(s) ({agents}). "
            f"Status: {inc.get('status', 'open')}. This is a provisional, evidence-based finding, not a confirmed attack.")


class Notifier:
    def __init__(self, db: Database, smtp_host: str | None, smtp_port: int, smtp_from: str,
                 webhook_secret: str | None = None):
        self.db = db
        self.smtp_host, self.smtp_port, self.smtp_from = smtp_host, smtp_port, smtp_from
        self.webhook_secret = webhook_secret or os.getenv("KX_WEBHOOK_SECRET") or None

    def destinations(self) -> list[dict[str, Any]]:
        return self.db.get_config("destinations", [
            {"id": "inapp", "channel": "inapp", "target": "console", "audience": "engineer",
             "min_severity": "medium", "enabled": True},
        ])

    def notify(self, inc: dict[str, Any], recon: dict[str, Any], reason: str,
               only: str | None = None) -> list[dict[str, Any]]:
        """Send to every enabled destination whose threshold the incident meets (or just `only`)."""
        payload = alert_payload(inc, recon)
        out = []
        for d in self.destinations():
            if not d.get("enabled", True):
                continue
            if only and d["id"] != only:
                continue
            if not only and not level_at_least(recon["severity"], d.get("min_severity", "high")):
                continue
            body = payload if d.get("audience", "engineer") == "engineer" else {
                "incident_id": inc["id"], "severity": recon["severity"], "summary": manager_text(inc, recon),
                "response_status": inc.get("status", "open"), "simulated": recon["simulated"]}
            out.append(self._send(d, inc["id"], {**body, "reason": reason}, inc, recon))
        return out

    def _send(self, d: dict[str, Any], incident_id: str, body: dict[str, Any], inc: dict[str, Any],
              recon: dict[str, Any]) -> dict[str, Any]:
        nid = f"N-{uuid.uuid4().hex[:10]}"
        created = time.time()
        status, resp, delivered = "failed", "", None
        try:
            if d["channel"] == "inapp":
                status, resp, delivered = "stored", "written to notifications table", time.time()
            elif d["channel"] == "email":
                if not self.smtp_host:
                    status, resp = "not_configured", "KX_SMTP_HOST is not set"
                else:
                    status, resp = self._email(d["target"], body, inc, recon)
                    delivered = time.time() if status == "accepted_by_smtp" else None
            elif d["channel"] == "webhook":
                status, resp = self._webhook(d["target"], body)
                delivered = time.time() if status == "delivered" else None
            else:
                status, resp = "failed", f"unknown channel {d['channel']}"
        except Exception as exc:  # provider error: record it, never claim delivery
            status, resp = "failed", f"{type(exc).__name__}: {exc}"[:500]
        rec = {"id": nid, "incident_id": incident_id, "channel": d["channel"], "destination": d["target"],
               "audience": d.get("audience", "engineer"), "created_at": created, "status": status,
               "provider_response": resp, "delivered_at": delivered, "payload": json.dumps(body, default=str)}
        self.db.execute("INSERT INTO notifications VALUES (:id,:incident_id,:channel,:destination,:audience,"
                        ":created_at,:status,:provider_response,:delivered_at,:payload)", rec)
        return rec

    def _email(self, to: str, body: dict[str, Any], inc: dict[str, Any], recon: dict[str, Any]) -> tuple[str, str]:
        msg = EmailMessage()
        msg["From"], msg["To"] = self.smtp_from, to
        msg["Subject"] = f"[Kausalyx {recon['severity'].upper()}] {inc['id']} {recon['classification'].replace('_', ' ')}"
        msg.set_content(body.get("summary") or json.dumps(body, indent=2, default=str))
        with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as s:
            refused = s.send_message(msg)
        if refused:
            return "failed", f"refused recipients: {refused}"
        return "accepted_by_smtp", f"{self.smtp_host}:{self.smtp_port} accepted the message"

    def _webhook(self, url: str, body: dict[str, Any]) -> tuple[str, str]:
        data = json.dumps(body, default=str).encode()
        headers = {"content-type": "application/json"}
        if self.webhook_secret:
            headers["x-kausalyx-signature"] = "sha256=" + hmac.new(self.webhook_secret.encode(), data, hashlib.sha256).hexdigest()
        r = httpx.post(url, content=data, headers=headers, timeout=10)
        if 200 <= r.status_code < 300:
            return "delivered", f"HTTP {r.status_code}"
        return "failed", f"HTTP {r.status_code}: {r.text[:200]}"


__all__ = ["Notifier", "alert_payload", "manager_text", "LEVELS", "level_at_least", "Severity"]
