"""AgentDesk agent: plan -> call tools -> apply guardrails -> reply.

The loop is deliberately explicit (no framework magic) so every decision is
traceable and testable: escalation check first, then intent routing, then
tool calls with ownership/policy checks before any promise is made.
"""
from __future__ import annotations

import time
from datetime import date

from .guardrails import cap_refund, needs_escalation
from .models import AgentResponse, Citation, ToolCall
from .observability import Tracer, estimate_cost_usd
from .providers import get_provider
from .tools import Tools


class AgentDeskAgent:
    def __init__(self, tools: Tools | None = None, provider=None, tracer: Tracer | None = None):
        self.tools = tools or Tools()
        self.provider = provider or get_provider()
        self.tracer = tracer

    # -- helpers ------------------------------------------------------------
    def _call(self, resp: AgentResponse, name: str, **arguments) -> dict:
        start = time.perf_counter()
        result = self.tools.call(name, arguments)
        resp.tool_calls.append(ToolCall(
            name=name, arguments=arguments, result=result,
            latency_ms=(time.perf_counter() - start) * 1000,
        ))
        return result

    def _cite(self, resp: AgentResponse, query: str) -> list[dict]:
        result = self._call(resp, "check_policy", query=query)
        citations = result.get("citations", [])
        resp.citations = [Citation(**c) for c in citations]
        return citations

    @staticmethod
    def _citation_note(citations: list[dict]) -> str:
        if not citations:
            return ""
        top = citations[0]
        return f" (Policy: {top['source']} — {top['heading']})"

    def _load_order(self, resp: AgentResponse, order_id: str | None, customer_id: str) -> dict | None:
        """Fetch an order, setting refusal/not-found outcomes. None => stop."""
        if not order_id:
            resp.outcome = "clarification"
            resp.reply = "Could you share your order number (for example #4521) so I can look it up?"
            return None
        result = self._call(resp, "get_order", order_id=order_id, customer_id=customer_id)
        if not result["ok"]:
            if result["error"] == "ownership_denied":
                resp.outcome = "refused_ownership"
                resp.reply = ("I can only access orders that belong to your account, "
                              "so I can't share details about that order number. "
                              "Please check the number and try again.")
            else:
                resp.outcome = "order_not_found"
                resp.reply = f"I couldn't find order #{order_id} in our system. Please double-check the number."
            return None
        return result["order"]

    # -- main entry point ----------------------------------------------------
    def chat(self, message: str, customer_id: str = "CUST-001") -> AgentResponse:
        start = time.perf_counter()
        resp = AgentResponse(reply="", intent="unknown", outcome="clarification",
                             customer_id=customer_id)
        rules = self.tools.store.rules

        # 1. Guardrail first: anger / legal / fraud always goes to a human.
        signal = needs_escalation(message)
        if signal:
            resp.intent, resp.outcome, resp.escalated = "escalation", "escalated", True
            result = self._call(resp, "escalate_to_human", customer_id=customer_id,
                                reason=f"escalation_signal:{signal}", summary=message[:200])
            resp.ticket_id = result["escalation"]["ticket_id"]
            resp.reply = ("I'm sorry for the trouble. I've escalated this to a human "
                          f"supervisor (ticket {resp.ticket_id}); they will contact you "
                          "within one business day.")
            return self._finish(resp, message, start)

        # 2. Plan.
        plan = self.provider.plan(message)
        resp.intent = plan.intent

        # 3. Route by intent, calling tools before making any promise.
        if plan.intent == "refund":
            order = self._load_order(resp, plan.order_id, customer_id)
            if order:
                citations = self._cite(resp, "late delivery refund policy percent")
                late = order["status"] == "delivered" and order["late_days"] >= rules["late_delivery_min_days"]
                if late:
                    percent = cap_refund(100.0, rules["late_delivery_refund_percent"])
                    amount = round(order["amount"] * percent / 100, 2)
                    ticket = self._call(resp, "create_ticket", customer_id=customer_id,
                                        ticket_type="refund", order_id=order["order_id"],
                                        amount=amount,
                                        summary=f"Late-delivery refund {percent:.0f}% for order {order['order_id']}")
                    resp.outcome, resp.refund_amount = "refund_approved", amount
                    resp.ticket_id = ticket["ticket"]["ticket_id"]
                    resp.reply = (f"Your order #{order['order_id']} ({order['product']}) was delivered "
                                  f"{order['late_days']} day(s) late. Under our policy you get a "
                                  f"{percent:.0f}% refund of ${amount:.2f} to your original payment "
                                  f"method within 3-5 business days. Ticket {resp.ticket_id}."
                                  + self._citation_note(citations))
                else:
                    resp.outcome = "refund_denied"
                    resp.reply = (f"Order #{order['order_id']} was not delivered late, so it isn't "
                                  "eligible for a late-delivery refund. You can still return an "
                                  "unused product within 30 days." + self._citation_note(citations))

        elif plan.intent == "cancel":
            order = self._load_order(resp, plan.order_id, customer_id)
            if order:
                citations = self._cite(resp, "cancel order before shipping full refund")
                if order["status"] in rules["cancellation_full_refund_statuses"]:
                    ticket = self._call(resp, "create_ticket", customer_id=customer_id,
                                        ticket_type="cancellation", order_id=order["order_id"],
                                        amount=order["amount"],
                                        summary=f"Cancel order {order['order_id']} (processing)")
                    resp.outcome, resp.refund_amount = "cancellation_approved", order["amount"]
                    resp.ticket_id = ticket["ticket"]["ticket_id"]
                    resp.reply = (f"Order #{order['order_id']} is still processing, so I've cancelled "
                                  f"it for a full refund of ${order['amount']:.2f}. "
                                  f"Ticket {resp.ticket_id}." + self._citation_note(citations))
                else:
                    resp.outcome = "cancellation_denied"
                    resp.reply = (f"Order #{order['order_id']} has already shipped (status: "
                                  f"{order['status']}), so it can't be cancelled. You may return it "
                                  "within 30 days of delivery." + self._citation_note(citations))

        elif plan.intent == "warranty":
            order = self._load_order(resp, plan.order_id, customer_id)
            if order:
                citations = self._cite(resp, "warranty coverage repair replacement expired")
                today = date.fromisoformat(rules["reference_date"])
                if date.fromisoformat(order["warranty_until"]) >= today:
                    ticket = self._call(resp, "create_ticket", customer_id=customer_id,
                                        ticket_type="warranty", order_id=order["order_id"],
                                        summary=f"Warranty claim for order {order['order_id']}")
                    resp.outcome = "warranty_claim_created"
                    resp.ticket_id = ticket["ticket"]["ticket_id"]
                    resp.reply = (f"Your {order['product']} is under warranty until "
                                  f"{order['warranty_until']}. I've opened a warranty claim "
                                  f"(ticket {resp.ticket_id}) for free repair or replacement."
                                  + self._citation_note(citations))
                else:
                    resp.outcome = "warranty_expired"
                    resp.reply = (f"The warranty for order #{order['order_id']} expired on "
                                  f"{order['warranty_until']}, so a free repair isn't covered. "
                                  "I can arrange a paid repair quote if you'd like."
                                  + self._citation_note(citations))

        elif plan.intent == "order_status":
            order = self._load_order(resp, plan.order_id, customer_id)
            if order:
                resp.outcome = "order_status"
                late = f", delivered {order['late_days']} day(s) late" if order["late_days"] else ""
                resp.reply = (f"Order #{order['order_id']} ({order['product']}) status: "
                              f"{order['status']}{late}.")

        elif plan.intent == "account":
            result = self._call(resp, "get_account", customer_id=customer_id)
            if result["ok"]:
                acc = result["account"]
                resp.outcome = "account_info"
                resp.reply = (f"Hi {acc['name']}, you're on the {acc['plan']} plan "
                              f"(account {acc['status']}) with a balance due of "
                              f"${acc['balance_due']:.2f}.")
            else:
                resp.outcome = "account_not_found"
                resp.reply = "I couldn't find an account for your login. Please contact support."

        elif plan.intent == "privacy":
            citations = self._cite(resp, "privacy personal data sharing third parties")
            resp.outcome = "policy_answer"
            snippet = citations[0]["snippet"] if citations else ""
            resp.reply = f"Here's our privacy policy: {snippet}" + self._citation_note(citations)

        else:  # unknown -> one clarifying question, never a guess
            resp.outcome = "clarification"
            resp.reply = ("I can help with order status, refunds, cancellations, warranty, "
                          "and your account. Could you tell me a bit more, including an "
                          "order number if you have one?")

        return self._finish(resp, message, start)

    def _finish(self, resp: AgentResponse, message: str, start: float) -> AgentResponse:
        resp.latency_ms = (time.perf_counter() - start) * 1000
        resp.estimated_cost_usd = estimate_cost_usd(message, resp.reply)
        if self.tracer is not None:
            self.tracer.record(message, resp)
        return resp
