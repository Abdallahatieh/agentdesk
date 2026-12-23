import json
import unittest

from agentdesk.mcp_server import MCPServer


class TestMCPProtocol(unittest.TestCase):
    def setUp(self):
        self.server = MCPServer()

    def test_initialize(self):
        r = self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(r["result"]["serverInfo"]["name"], "agentdesk")

    def test_tools_list(self):
        r = self.server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in r["result"]["tools"]}
        self.assertEqual(names, {"get_order", "get_account", "check_policy",
                                 "create_ticket", "escalate_to_human"})

    def test_tools_call_get_order(self):
        r = self.server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                "params": {"name": "get_order",
                                           "arguments": {"order_id": "4521",
                                                         "customer_id": "CUST-001"}}})
        payload = json.loads(r["result"]["content"][0]["text"])
        self.assertTrue(payload["ok"])
        self.assertFalse(r["result"]["isError"])

    def test_tools_call_ownership_error_flagged(self):
        r = self.server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                "params": {"name": "get_order",
                                           "arguments": {"order_id": "4521",
                                                         "customer_id": "CUST-002"}}})
        self.assertTrue(r["result"]["isError"])

    def test_unknown_method(self):
        r = self.server.handle({"jsonrpc": "2.0", "id": 5, "method": "bogus"})
        self.assertEqual(r["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
