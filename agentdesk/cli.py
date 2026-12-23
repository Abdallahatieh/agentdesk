"""CLI: chat with AgentDesk, or summarize traces.

  python -m agentdesk.cli chat "My order #4521 arrived late, I want a refund"
  python -m agentdesk.cli chat --customer CUST-002 "Where is order #4525?"
  python -m agentdesk.cli summary
"""
from __future__ import annotations

import argparse
import json

from .agent import AgentDeskAgent
from .observability import Tracer, load_traces, summarize


def main() -> None:
    parser = argparse.ArgumentParser(prog="agentdesk")
    sub = parser.add_subparsers(dest="command", required=True)
    chat = sub.add_parser("chat")
    chat.add_argument("message")
    chat.add_argument("--customer", default="CUST-001")
    sub.add_parser("summary")
    args = parser.parse_args()

    if args.command == "summary":
        print(json.dumps(summarize(load_traces()), indent=2))
        return
    agent = AgentDeskAgent(tracer=Tracer())
    resp = agent.chat(args.message, customer_id=args.customer)
    print(resp.reply)
    print(f"\n[intent={resp.intent} outcome={resp.outcome} tools={resp.tools_used} "
          f"latency={resp.latency_ms:.1f}ms est_cost=${resp.estimated_cost_usd:.6f}]")


if __name__ == "__main__":
    main()
