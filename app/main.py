"""FastAPI service for AgentDesk.

  uvicorn app.main:app --reload     # then open demo/index.html

The import is guarded so the core package and its tests run with zero
third-party dependencies; FastAPI is only needed to serve HTTP.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agentdesk.agent import AgentDeskAgent  # noqa: E402
from agentdesk.observability import Tracer, summarize  # noqa: E402

try:
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
except ImportError:  # pragma: no cover - exercised only without fastapi
    FastAPI = None


if FastAPI is not None:
    app = FastAPI(title="AgentDesk", version="0.1.0",
                  description="Tool-using AI customer-support agent")
    app.add_middleware(CORSMiddleware, allow_origins=["*"],
                       allow_methods=["*"], allow_headers=["*"])
    _tracer = Tracer()
    _agent = AgentDeskAgent(tracer=_tracer)

    class ChatRequest(BaseModel):
        message: str
        customer_id: str = "CUST-001"

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": _agent.provider.name}

    @app.post("/chat")
    def chat(req: ChatRequest) -> dict:
        return _agent.chat(req.message, customer_id=req.customer_id).to_dict()

    @app.get("/metrics")
    def metrics() -> dict:
        return summarize(_tracer.records)
else:  # pragma: no cover
    app = None
