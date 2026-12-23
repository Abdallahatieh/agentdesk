# AgentDesk 🎧

**A tool-using AI customer-support agent that doesn't just chat — it looks up
orders, reads policy, creates tickets, and knows when to hand off to a human.**

Built as a production-style AI-engineering project: a custom **MCP tool
server**, **RAG policy lookup with citations**, **guardrails**, a
**50-scenario eval harness gated in CI**, structured **tracing with cost
estimates**, a FastAPI service, and a **voice demo** (speech in, speech out).

It runs **fully offline with zero API keys** thanks to a deterministic mock
planner, so anyone can clone it and reproduce every number below.

> Customer: *"My order #4521 arrived late. I want a refund please."*
> AgentDesk: *(checks the order, reads the refund policy, creates a ticket)*
> "Your order #4521 (Wi-Fi 6 Router) was delivered 3 day(s) late. Under our
> policy you get a 20% refund of $24.00 … Ticket T-1001.
> (Policy: refund-policy.md — Late delivery refund)"

## ▶️ Live demo

**[abdallahatieh.github.io/agentdesk](https://abdallahatieh.github.io/agentdesk/)** —
try AgentDesk right in your browser, no install and no API keys. Pick a demo
customer or tap a scenario (late refund, tracking, cancellation, warranty,
someone else's order, angry-customer escalation, account, privacy), chat by
text or voice, and watch every reply's tool-call trace
(`get_order → check_policy → create_ticket`), policy citations, latency, and
estimated cost. The page is a self-contained in-browser port of the agent
logic in this repo ([`docs/index.html`](docs/index.html), served via GitHub Pages).

Prefer the real backend? The full **FastAPI service** (`/chat`, `/health`,
`/metrics`) runs locally with `uvicorn app.main:app` or Docker, and the
included [`render.yaml`](render.yaml) deploys it to Render's free tier
straight from this repo.

## Why this exists

Every bank, telecom, and e-commerce company wants an AI support agent. The
hard part is not the model — it's making the agent **reliable** (calls the
right tools), **safe** (never promises what policy doesn't allow, never leaks
another customer's data), and **measurable** (evals + tracing + cost per
ticket). AgentDesk is built around those three properties.

## Architecture

```mermaid
flowchart LR
    U[Customer<br/>text or voice] --> API[FastAPI /chat]
    API --> A[AgentDesk agent]
    A --> G{Guardrails<br/>anger / legal / fraud?}
    G -- yes --> E[escalate_to_human]
    G -- no --> P[Planner<br/>mock offline · Gemini/OpenAI optional]
    P --> T[Tools]
    T --> O[get_order<br/>ownership-checked]
    T --> AC[get_account]
    T --> R[check_policy<br/>BM25 RAG + citations]
    T --> TK[create_ticket]
    MCP[MCP server<br/>stdio JSON-RPC] --> T
    A --> TR[(Trace log<br/>JSONL · latency · cost)]
    EV[Eval harness<br/>50 scenarios] --> A
```

The same tool functions power the agent in-process **and** the MCP server, so
any MCP client (Claude Desktop, an IDE agent) can call `get_order`,
`check_policy`, `create_ticket`, and `escalate_to_human` directly — with the
ownership checks enforced at the tool boundary.

## Quickstart (no keys, no installs for the core)

```bash
git clone <this-repo> && cd agentdesk

# Chat from the CLI (Python 3.10+, standard library only)
python -m agentdesk.cli chat "My order #4521 arrived late. I want a refund please."
python -m agentdesk.cli chat --customer CUST-002 "Where is order #4525?"
python -m agentdesk.cli summary          # aggregate the trace log

# Run the tests and the eval harness
python -m unittest discover -s tests -v
python evals/run_evals.py --check

# MCP server (stdio JSON-RPC: initialize / tools/list / tools/call)
python -m agentdesk.mcp_server

# HTTP API + voice demo
pip install -r requirements.txt
uvicorn app.main:app --reload           # then open demo/index.html
# or: docker compose up --build
```

Demo customers are seeded (`CUST-001` … `CUST-005`) with fictional orders and
policy documents under `data/`, so every flow above works out of the box.

## Eval results (measured, reproducible)

50 scripted customer scenarios (`evals/scenarios.json`) covering late-delivery
refunds, denied refunds, order tracking, cancellations, warranty claims,
account questions, privacy, angry/legal escalations, cross-customer access
attempts, unknown orders, and vague messages. Each scenario asserts the exact
tool sequence, outcome, and escalation decision.

| Metric | Result |
|---|---|
| Task success rate | **100%** (50/50) |
| Tool-call accuracy (exact sequence) | **100%** |
| Escalation correctness | **100%** |
| Avg latency per conversation | **~0.1 ms** (mock planner, local; exact run in evals/results.json) |
| Avg estimated cost per ticket | **$0.000024** (mock cost model, see below) |

Honest caveats: these numbers are from the **deterministic mock planner** —
they prove the tool/guardrail/policy logic is correct and give CI a regression
gate (`--check` fails below 90%). A real LLM planner will be slower, cost
real money, and score below 100%; the harness exists precisely to measure
that drop. Cost uses an explicit estimate model (small hosted LLM at
$0.15/1M input + $0.60/1M output tokens, ~4 chars/token); the mock itself
costs $0. Full per-scenario output: `evals/results.json`.

## Guardrails

- **Ownership:** `get_order` only returns an order to its owner; the agent
  never confirms details of another customer's order.
- **Refund cap:** refund promises are capped at the policy percentage
  (`cap_refund`), whatever the customer asks for.
- **Escalation first:** anger, legal threats, chargebacks, or fraud signals
  route straight to a human — before any other processing.
- **Grounded policy claims:** every policy statement carries a citation to
  the retrieved document chunk (BM25 over `data/policies/*.md`).
- **PII hygiene:** account responses exclude email/phone; trace logs redact
  emails, phone numbers, and card-like numbers.
- **No guessing:** unclear requests get one clarifying question.

## Design decisions

- **Stdlib-first core.** The agent, MCP server, RAG, evals, and tests need
  zero third-party packages — clone and run anywhere, CI needs no installs.
  FastAPI is only for the HTTP layer (guarded import).
- **Provider abstraction.** `MockPlanner` (deterministic, offline) is the
  default; `GeminiProvider` / `OpenAIProvider` stubs activate via env vars
  (`AGENTDESK_PROVIDER`, see `.env.example`) with mock fallback. No keys in code.
- **Explicit agent loop, no framework magic.** Escalation check → plan →
  tool calls → guardrailed reply. Every step lands in the trace log.
- **BM25 before embeddings.** Policy docs are small and keyword-rich; BM25
  with heading weighting retrieves the right clause with a citation and no
  vector DB to operate. The `check_policy` interface allows swapping in
  embeddings later without touching the agent.
- **Evals as a CI gate, not a screenshot.** Success is defined per scenario
  (tools + outcome + escalation), and CI fails if it regresses.

## Project layout

```
agentdesk/   agent, providers, tools, rag (BM25), guardrails, mcp_server, cli, observability
app/         FastAPI service (/chat, /health, /metrics)
data/        seed orders/accounts, policy_rules.json, policies/*.md
demo/        chat + voice UI (Web Speech API, graceful fallback)
evals/       50 scenarios, runner, results.json
tests/       25 unit tests (tools, guardrails, RAG, agent flows, MCP protocol)
docs/        ARCHITECTURE.md, index.html (GitHub Pages live demo)
```

## Roadmap

- [ ] Wire a real LLM planner (Gemini function-calling) and publish the eval delta vs mock
- [ ] Streaming voice pipeline (WebRTC, barge-in, latency budget) replacing browser speech APIs
- [ ] Embedding-based policy retrieval + hybrid search, compared against BM25 in evals
- [ ] Persistent store (Postgres) + multi-turn conversation memory
- [ ] Deploy the demo (Fly.io/Railway) with a public URL and rate limiting
- [ ] Arabic (Gulf dialect) support as an additional language pack

## CV bullet

> Built **AgentDesk**, a tool-using AI customer-support agent (custom MCP
> server, BM25 RAG policy lookup with citations, guardrails, human handoff)
> with a 50-scenario eval harness gated in CI (100% task success on the
> deterministic offline planner), structured tracing with per-ticket cost
> estimates, FastAPI + Docker deployment, and a voice demo.

## License

MIT
