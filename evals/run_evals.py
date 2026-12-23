"""Eval harness: 50 scripted customer scenarios, run against the mock
provider (deterministic, offline, zero cost). Reports task success rate,
tool-call accuracy, escalation correctness, latency, and estimated cost.

  python -m evals.run_evals            # writes evals/results.json
  python evals/run_evals.py --check    # exit 1 if success rate < 90% (CI gate)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agentdesk.agent import AgentDeskAgent  # noqa: E402
from agentdesk.observability import Tracer  # noqa: E402

SCENARIOS = ROOT / "evals" / "scenarios.json"
RESULTS = ROOT / "evals" / "results.json"


def run() -> dict:
    scenarios = json.loads(SCENARIOS.read_text())
    rows, successes, tool_exact, esc_correct = [], 0, 0, 0
    total_latency, total_cost = 0.0, 0.0
    for sc in scenarios:
        agent = AgentDeskAgent(tracer=Tracer(path=None))  # fresh state per scenario
        start = time.perf_counter()
        resp = agent.chat(sc["message"], customer_id=sc["customer_id"])
        latency_ms = (time.perf_counter() - start) * 1000
        tools_ok = resp.tools_used == sc["expected_tools"]
        outcome_ok = resp.outcome == sc["expected_outcome"]
        esc_ok = resp.escalated == sc["expect_escalation"]
        success = tools_ok and outcome_ok and esc_ok
        successes += success
        tool_exact += tools_ok
        esc_correct += esc_ok
        total_latency += latency_ms
        total_cost += resp.estimated_cost_usd
        rows.append({
            "id": sc["id"], "category": sc["category"], "success": success,
            "expected_outcome": sc["expected_outcome"], "actual_outcome": resp.outcome,
            "expected_tools": sc["expected_tools"], "actual_tools": resp.tools_used,
            "escalated": resp.escalated, "latency_ms": round(latency_ms, 3),
            "estimated_cost_usd": resp.estimated_cost_usd,
        })
    n = len(scenarios)
    summary = {
        "provider": "mock (deterministic, offline)",
        "scenarios": n,
        "task_success_rate": round(successes / n, 4),
        "tool_call_accuracy": round(tool_exact / n, 4),
        "escalation_correctness": round(esc_correct / n, 4),
        "avg_latency_ms": round(total_latency / n, 3),
        "avg_estimated_cost_usd_per_ticket": round(total_cost / n, 6),
        "cost_model": "estimate only: small hosted LLM at $0.15/1M input + $0.60/1M output tokens, ~4 chars/token; mock provider itself costs $0",
        "failures": [r for r in rows if not r["success"]],
        "results": rows,
    }
    RESULTS.write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if success rate < 0.90")
    args = parser.parse_args()
    s = run()
    print(f"Scenarios:               {s['scenarios']}")
    print(f"Task success rate:       {s['task_success_rate']:.1%}")
    print(f"Tool-call accuracy:      {s['tool_call_accuracy']:.1%}")
    print(f"Escalation correctness:  {s['escalation_correctness']:.1%}")
    print(f"Avg latency:             {s['avg_latency_ms']} ms")
    print(f"Avg est. cost / ticket:  ${s['avg_estimated_cost_usd_per_ticket']:.6f} (mock cost model)")
    for f in s["failures"]:
        print(f"  FAIL {f['id']} [{f['category']}] expected {f['expected_outcome']}/{f['expected_tools']} "
              f"got {f['actual_outcome']}/{f['actual_tools']}")
    if args.check and s["task_success_rate"] < 0.90:
        sys.exit(1)


if __name__ == "__main__":
    main()
