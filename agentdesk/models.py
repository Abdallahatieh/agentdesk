"""Structured data types for AgentDesk (stdlib dataclasses, zero dependencies)."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0


@dataclass
class Citation:
    source: str
    heading: str
    snippet: str
    score: float


@dataclass
class AgentResponse:
    reply: str
    intent: str
    outcome: str
    customer_id: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    escalated: bool = False
    ticket_id: str | None = None
    refund_amount: float | None = None
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0

    @property
    def tools_used(self) -> list[str]:
        return [t.name for t in self.tool_calls]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
