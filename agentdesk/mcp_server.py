"""Custom MCP server: exposes AgentDesk tools over stdio JSON-RPC.

Implements the Model Context Protocol handshake (initialize), tools/list and
tools/call, so any MCP client (Claude Desktop, an IDE agent, ...) can use
get_order / check_policy / create_ticket / escalate_to_human directly.

Run:  python -m agentdesk.mcp_server
"""
from __future__ import annotations

import json
import sys

from .tools import Tools

PROTOCOL_VERSION = "2024-11-05"


class MCPServer:
    def __init__(self, tools: Tools | None = None):
        self.tools = tools or Tools()

    def handle(self, request: dict) -> dict | None:
        method = request.get("method", "")
        req_id = request.get("id")
        params = request.get("params") or {}

        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "agentdesk", "version": "0.1.0"},
            }
        elif method == "notifications/initialized":
            return None  # notification: no response
        elif method == "tools/list":
            result = {"tools": [
                {"name": name, "description": spec["description"],
                 "inputSchema": spec["input_schema"]}
                for name, spec in self.tools.registry().items()
            ]}
        elif method == "tools/call":
            name = params.get("name", "")
            arguments = params.get("arguments") or {}
            outcome = self.tools.call(name, arguments)
            result = {
                "content": [{"type": "text", "text": json.dumps(outcome)}],
                "isError": not outcome.get("ok", False),
            }
        elif method == "ping":
            result = {}
        else:
            return {"jsonrpc": "2.0", "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def serve_stdio(self, stdin=None, stdout=None) -> None:
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError:
                continue
            response = self.handle(request)
            if response is not None:
                try:
                    stdout.write(json.dumps(response) + "\n")
                    stdout.flush()
                except BrokenPipeError:
                    return


if __name__ == "__main__":
    MCPServer().serve_stdio()
