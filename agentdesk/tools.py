"""AgentDesk tools — the agent's hands.

The same tool functions are used in-process by the agent and exposed over
the wire by the MCP server (agentdesk/mcp_server.py). Ownership checks live
here, at the tool boundary, so no caller can bypass them.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .guardrails import owns_order
from .rag import PolicyIndex

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


class Store:
    """Seed data + in-memory tickets/escalations (swap for a DB in prod)."""

    def __init__(self, data_dir: Path = DATA_DIR):
        self.orders = {o["order_id"]: o for o in json.loads((data_dir / "orders.json").read_text())}
        self.accounts = {a["customer_id"]: a for a in json.loads((data_dir / "accounts.json").read_text())}
        self.rules = json.loads((data_dir / "policy_rules.json").read_text())
        self.policy = PolicyIndex(data_dir / "policies")
        self.tickets: list[dict] = []
        self.escalations: list[dict] = []
        self._ticket_seq = 1000


class Tools:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()

    # -- tool implementations ---------------------------------------------
    def get_order(self, order_id: str, customer_id: str) -> dict:
        order = self.store.orders.get(str(order_id))
        if order is None:
            return {"ok": False, "error": "order_not_found", "order_id": str(order_id)}
        if not owns_order(order, customer_id):
            # Never confirm details of another customer's order.
            return {"ok": False, "error": "ownership_denied", "order_id": str(order_id)}
        return {"ok": True, "order": order}

    def get_account(self, customer_id: str) -> dict:
        account = self.store.accounts.get(customer_id)
        if account is None:
            return {"ok": False, "error": "account_not_found", "customer_id": customer_id}
        safe = {k: account[k] for k in ("customer_id", "name", "plan", "balance_due", "status")}
        return {"ok": True, "account": safe}

    def check_policy(self, query: str, top_k: int = 3) -> dict:
        citations = self.store.policy.search(query, top_k=top_k)
        return {"ok": bool(citations), "citations": [asdict(c) for c in citations]}

    def create_ticket(self, customer_id: str, ticket_type: str, summary: str,
                      order_id: str | None = None, amount: float | None = None) -> dict:
        self.store._ticket_seq += 1
        ticket = {
            "ticket_id": f"T-{self.store._ticket_seq}",
            "customer_id": customer_id,
            "type": ticket_type,
            "summary": summary,
            "order_id": order_id,
            "amount": amount,
            "status": "open",
        }
        self.store.tickets.append(ticket)
        return {"ok": True, "ticket": ticket}

    def escalate_to_human(self, customer_id: str, reason: str, summary: str = "") -> dict:
        self.store._ticket_seq += 1
        esc = {
            "ticket_id": f"T-{self.store._ticket_seq}",
            "customer_id": customer_id,
            "reason": reason,
            "summary": summary,
            "status": "escalated",
        }
        self.store.escalations.append(esc)
        return {"ok": True, "escalation": esc}

    # -- registry (shared by agent + MCP server) ----------------------------
    def registry(self) -> dict[str, dict]:
        return {
            "get_order": {
                "description": "Look up an order by id. Only returns the order if it belongs to the requesting customer.",
                "input_schema": {"type": "object", "properties": {
                    "order_id": {"type": "string"}, "customer_id": {"type": "string"}},
                    "required": ["order_id", "customer_id"]},
                "fn": self.get_order,
            },
            "get_account": {
                "description": "Get the requesting customer's own account: plan, balance due, status.",
                "input_schema": {"type": "object", "properties": {
                    "customer_id": {"type": "string"}}, "required": ["customer_id"]},
                "fn": self.get_account,
            },
            "check_policy": {
                "description": "Search company policy documents (refund, cancellation, warranty, privacy, escalation) and return cited passages.",
                "input_schema": {"type": "object", "properties": {
                    "query": {"type": "string"}, "top_k": {"type": "integer"}},
                    "required": ["query"]},
                "fn": self.check_policy,
            },
            "create_ticket": {
                "description": "Create a support ticket (refund, cancellation, warranty claim).",
                "input_schema": {"type": "object", "properties": {
                    "customer_id": {"type": "string"}, "ticket_type": {"type": "string"},
                    "summary": {"type": "string"}, "order_id": {"type": "string"},
                    "amount": {"type": "number"}},
                    "required": ["customer_id", "ticket_type", "summary"]},
                "fn": self.create_ticket,
            },
            "escalate_to_human": {
                "description": "Hand the conversation to a human supervisor with a reason.",
                "input_schema": {"type": "object", "properties": {
                    "customer_id": {"type": "string"}, "reason": {"type": "string"},
                    "summary": {"type": "string"}},
                    "required": ["customer_id", "reason"]},
                "fn": self.escalate_to_human,
            },
        }

    def call(self, name: str, arguments: dict) -> dict:
        entry = self.registry().get(name)
        if entry is None:
            return {"ok": False, "error": f"unknown_tool:{name}"}
        try:
            return entry["fn"](**arguments)
        except TypeError as exc:
            return {"ok": False, "error": f"bad_arguments:{exc}"}
