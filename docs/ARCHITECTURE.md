# AgentDesk architecture

## Request lifecycle

1. **Guardrail gate** (`agentdesk/guardrails.py`): escalation signals
   (anger, legal, chargeback, fraud) short-circuit to `escalate_to_human`
   before any planning. Safety checks never depend on the LLM.
2. **Planning** (`agentdesk/providers.py`): a provider turns the message
   into a `Plan` (intent + order id). Default is the deterministic
   `MockPlanner`; Gemini/OpenAI stubs share the same interface and fall
   back to mock without keys.
3. **Tool execution** (`agentdesk/tools.py`): the agent calls tools through
   a registry. Ownership is enforced inside `get_order`, so in-process and
   MCP callers get identical protection.
4. **Policy grounding** (`agentdesk/rag.py`): `check_policy` runs BM25 over
   heading-level chunks of `data/policies/*.md` (heading terms weighted 3x)
   and returns citations the reply must reference.
5. **Promise checks**: refund amounts pass through `cap_refund` against
   `data/policy_rules.json`; tickets are only created after policy checks.
6. **Tracing** (`agentdesk/observability.py`): every conversation appends a
   JSONL trace (intent, outcome, per-tool latency, cost estimate,
   PII-redacted message). `python -m agentdesk.cli summary` aggregates it.

## MCP server

`agentdesk/mcp_server.py` speaks MCP over stdio JSON-RPC:
`initialize`, `tools/list`, `tools/call`, `ping`. Tool schemas come from the
same registry the agent uses, so the two surfaces cannot drift apart.

## Evals

`evals/scenarios.json` holds 50 scenarios with expected tool sequences,
outcomes, and escalation flags. `evals/run_evals.py` runs each against a
fresh agent (isolated ticket state), writes `evals/results.json`, and with
`--check` exits non-zero below 90% success — the CI gate in
`.github/workflows/ci.yml`.

## Scaling notes

- Swap `Store` (in-memory seed data) for Postgres; tool signatures stay.
- Swap BM25 for embeddings behind `check_policy`; keep citations.
- Add a real LLM planner behind the provider interface; keep the mock for
  CI so evals stay deterministic and free.
