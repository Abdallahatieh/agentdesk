"""LLM provider abstraction.

Default: MockPlanner — a deterministic, offline intent planner. It needs no
API key, costs nothing, and makes evals perfectly reproducible in CI.

Optional: GeminiProvider / OpenAIProvider stubs. They activate only when the
matching API key env var is set; the agent falls back to MockPlanner
otherwise. Keys are read from the environment, never hard-coded.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass
class Plan:
    intent: str
    order_id: str | None = None
    confidence: float = 1.0


_ORDER_RE = re.compile(r"#?\b(\d{4})\b")

_INTENT_KEYWORDS: list[tuple[str, list[str]]] = [
    ("privacy", ["privacy", "personal data", "third parties", "my data"]),
    ("warranty", ["warranty", "stopped working", "broken", "repair"]),
    ("cancel", ["cancel"]),
    ("refund", ["refund", "money back"]),
    ("account", ["account", "balance", "my plan", "bill"]),
    ("order_status", ["where is", "status", "delivery", "track", "arrive", "order"]),
]


class MockPlanner:
    """Deterministic rule-based planner (the offline default)."""

    name = "mock"

    def plan(self, message: str) -> Plan:
        low = message.lower()
        m = _ORDER_RE.search(message)
        order_id = m.group(1) if m else None
        for intent, keywords in _INTENT_KEYWORDS:
            if any(k in low for k in keywords):
                # Order-status needs an order reference to be actionable;
                # a bare "order" mention without one is still routed here
                # and the agent asks for the number.
                return Plan(intent=intent, order_id=order_id, confidence=0.95)
        return Plan(intent="unknown", order_id=order_id, confidence=0.3)


class GeminiProvider:
    """Stub: wire google-generativeai here when GEMINI_API_KEY is set.

    The real implementation would send the message + tool schemas to Gemini
    function-calling and translate the result into a Plan. Until then it
    delegates planning to MockPlanner so behaviour stays identical offline.
    """

    name = "gemini"

    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY")
        self._fallback = MockPlanner()

    def plan(self, message: str) -> Plan:
        if not self.api_key:
            return self._fallback.plan(message)
        # TODO: call Gemini function-calling; fall back on any error.
        return self._fallback.plan(message)


class OpenAIProvider:
    """Stub: wire the OpenAI SDK here when OPENAI_API_KEY is set."""

    name = "openai"

    def __init__(self):
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self._fallback = MockPlanner()

    def plan(self, message: str) -> Plan:
        if not self.api_key:
            return self._fallback.plan(message)
        # TODO: call OpenAI tool-calling; fall back on any error.
        return self._fallback.plan(message)


def get_provider(name: str | None = None):
    name = (name or os.environ.get("AGENTDESK_PROVIDER", "mock")).lower()
    if name == "gemini":
        return GeminiProvider()
    if name == "openai":
        return OpenAIProvider()
    return MockPlanner()
