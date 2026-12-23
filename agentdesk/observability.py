"""Observability: one structured JSON trace per conversation.

Every trace records intent, outcome, tool calls with latency, token/cost
estimates, and a PII-redacted copy of the customer message. The summary
command aggregates traces into the numbers a support team actually watches.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .guardrails import redact_pii
from .models import AgentResponse

DEFAULT_TRACE_PATH = Path(__file__).resolve().parent.parent / "traces.jsonl"

# Mock cost model (clearly an estimate): a small hosted LLM at
# $0.15 / 1M input tokens and $0.60 / 1M output tokens.
INPUT_USD_PER_TOKEN = 0.15 / 1_000_000
OUTPUT_USD_PER_TOKEN = 0.60 / 1_000_000


def estimate_cost_usd(input_text: str, output_text: str) -> float:
    """Rough token estimate: ~4 characters per token."""
    in_tokens = max(1, len(input_text) // 4)
    out_tokens = max(1, len(output_text) // 4)
    return round(in_tokens * INPUT_USD_PER_TOKEN + out_tokens * OUTPUT_USD_PER_TOKEN, 6)


class Tracer:
    def __init__(self, path: Path | None = DEFAULT_TRACE_PATH):
        self.path = path
        self.records: list[dict] = []

    def record(self, message: str, response: AgentResponse) -> dict:
        rec = {
            "customer_id": response.customer_id,
            "message_redacted": redact_pii(message),
            "intent": response.intent,
            "outcome": response.outcome,
            "escalated": response.escalated,
            "ticket_id": response.ticket_id,
            "tools": [
                {"name": t.name, "latency_ms": round(t.latency_ms, 3),
                 "ok": bool(t.result.get("ok"))}
                for t in response.tool_calls
            ],
            "latency_ms": round(response.latency_ms, 3),
            "estimated_cost_usd": response.estimated_cost_usd,
        }
        self.records.append(rec)
        if self.path is not None:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        return rec


def summarize(records: list[dict]) -> dict:
    if not records:
        return {"conversations": 0}
    n = len(records)
    return {
        "conversations": n,
        "escalation_rate": round(sum(r["escalated"] for r in records) / n, 4),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in records) / n, 3),
        "avg_estimated_cost_usd": round(sum(r["estimated_cost_usd"] for r in records) / n, 6),
        "outcomes": dict(Counter(r["outcome"] for r in records)),
        "tool_usage": dict(Counter(t["name"] for r in records for t in r["tools"])),
    }


def load_traces(path: Path = DEFAULT_TRACE_PATH) -> list[dict]:
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
