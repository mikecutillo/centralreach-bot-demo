"""
Vercel Serverless Function — POST /api/triage

Wraps the bot's triage flow in an HTTP endpoint. Same code as the CLI; just a
different entry point.

Request:
    POST /api/triage
    Content-Type: application/json
    Body: { "account": "Acme ABA Clinic", "write": false }

    OR

    GET /api/triage?account=Acme+ABA+Clinic&write=false

Response (200):
    {
      "account": "Acme ABA Clinic",
      "risk_scores": [
        { "opportunity_id": "...", "at_risk": true, "confidence": 0.78, ... }
      ],
      "proposed_writes": [
        { "action": "create_activity", "target_id": "...", "fields": {...}, "rationale": "..." }
      ],
      "dry_run": true,
      "executed_writes": [],
      "model": "claude-sonnet-4-6",
      "ms_total": 4231
    }

Env vars required on Vercel:
    SFDC_DOMAIN, SFDC_CLIENT_ID, SFDC_CLIENT_SECRET, ANTHROPIC_API_KEY

Safety:
  - Default dry_run = true. Caller must explicitly pass write=true to commit
    Salesforce writes.
  - No rate limiting yet — for production add IP-based throttling.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Vercel runs each function in /var/task. Make the src/ package importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.llm_agent import TriageAgent  # noqa: E402
from src.sfdc_client import SFDCClient  # noqa: E402


def _do_triage(account_name: str, write: bool) -> dict:
    """Run the triage flow and return a JSON-serializable result dict."""
    t0 = time.time()
    sf = SFDCClient()
    graph = sf.read_account_graph(account_name)
    agent = TriageAgent()
    decision = agent.triage(graph)

    executed_writes: list[dict] = []
    if write and decision.proposed_writes:
        for w in decision.proposed_writes:
            try:
                if w.action == "create_activity":
                    subject = w.fields.get("Subject") or w.rationale[:80]
                    description = w.fields.get("Description") or w.rationale
                    new_id = sf.write_activity(w.target_id, subject, description)
                    executed_writes.append({"action": w.action, "target_id": w.target_id, "new_id": new_id})
                elif w.action == "update_opportunity":
                    sf.update_opportunity(w.target_id, w.fields)
                    executed_writes.append({"action": w.action, "target_id": w.target_id, "new_id": w.target_id})
            except Exception as e:
                executed_writes.append({"action": w.action, "target_id": w.target_id, "error": str(e)})

    return {
        "account": account_name,
        "account_id": graph.account.id,
        "ontology_summary": {
            "contacts": len(graph.contacts),
            "opportunities": len(graph.opportunities),
            "activities": len(graph.activities),
        },
        "risk_scores": [rs.model_dump(mode="json") for rs in decision.risk_scores],
        "proposed_writes": [pw.model_dump(mode="json") for pw in decision.proposed_writes],
        "dry_run": not write,
        "executed_writes": executed_writes,
        "model": agent.provider.model if hasattr(agent.provider, "model") else "unknown",
        "ms_total": int((time.time() - t0) * 1000),
    }


def _read_params(handler: "handler") -> tuple[str | None, bool]:
    """Extract (account, write) from either query string or JSON body."""
    parsed = urlparse(handler.path)
    qs = parse_qs(parsed.query or "")
    account = (qs.get("account") or [None])[0]
    write_str = (qs.get("write") or ["false"])[0].lower()

    if handler.command == "POST":
        length = int(handler.headers.get("Content-Length", 0) or 0)
        if length > 0:
            raw = handler.rfile.read(length).decode("utf-8")
            try:
                body = json.loads(raw)
                account = body.get("account", account)
                if "write" in body:
                    write_str = str(body["write"]).lower()
            except json.JSONDecodeError:
                pass

    write = write_str in ("true", "1", "yes")
    return account, write


class handler(BaseHTTPRequestHandler):
    """Vercel Python serverless handler. Class MUST be named `handler`."""

    def _respond(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):  # noqa: N802
        self._respond(204, {})

    def do_GET(self):  # noqa: N802
        self._handle()

    def do_POST(self):  # noqa: N802
        self._handle()

    def _handle(self):
        try:
            account, write = _read_params(self)
            if not account:
                self._respond(400, {
                    "error": "missing required parameter 'account'",
                    "usage": {
                        "GET":  "/api/triage?account=Acme+ABA+Clinic",
                        "POST": "/api/triage with JSON body { \"account\": \"Acme ABA Clinic\", \"write\": false }",
                    },
                })
                return
            result = _do_triage(account, write)
            self._respond(200, result)
        except Exception as e:
            self._respond(500, {
                "error": "internal_error",
                "message": str(e),
                "traceback": traceback.format_exc().splitlines()[-8:],
            })
