"""Guardrails: the rules that keep the agent safe and inside policy.

1. Ownership: a customer can only ever see their own orders/account.
2. Refund cap: never promise more than policy allows.
3. Escalation: anger, legal threats, fraud/chargeback -> human, always.
4. PII redaction: emails/phones/card-like numbers never reach the logs.
"""
from __future__ import annotations

import re

ESCALATION_SIGNALS = [
    "lawyer", "sue", "legal", "court", "chargeback", "police", "scam",
    "fraud", "furious", "manager", "supervisor", "escalate", "human",
    "unacceptable", "angry", "complaint to the regulator",
]

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"\+?\d[\d\s-]{7,}\d")
_CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")


def needs_escalation(message: str) -> str | None:
    """Return the matched escalation signal, or None."""
    low = message.lower()
    for signal in ESCALATION_SIGNALS:
        if signal in low:
            return signal
    return None


def owns_order(order: dict, customer_id: str) -> bool:
    return order.get("customer_id") == customer_id


def cap_refund(requested_percent: float, policy_percent: float) -> float:
    """A refund promise may never exceed the policy percentage."""
    return min(requested_percent, policy_percent)


def redact_pii(text: str) -> str:
    text = _EMAIL.sub("[redacted-email]", text)
    text = _CARD.sub("[redacted-card]", text)
    text = _PHONE.sub("[redacted-phone]", text)
    return text
