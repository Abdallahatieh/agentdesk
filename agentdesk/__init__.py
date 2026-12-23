"""AgentDesk — a tool-using AI customer-support agent with guardrails,
RAG policy lookup, an MCP tool server, evals, and tracing."""
from .agent import AgentDeskAgent
from .models import AgentResponse

__all__ = ["AgentDeskAgent", "AgentResponse"]
__version__ = "0.1.0"
