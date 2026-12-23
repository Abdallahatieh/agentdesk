import unittest

from agentdesk.tools import Tools


class TestTools(unittest.TestCase):
    def setUp(self):
        self.tools = Tools()

    def test_get_own_order(self):
        r = self.tools.get_order("4521", "CUST-001")
        self.assertTrue(r["ok"])
        self.assertEqual(r["order"]["product"], "Wi-Fi 6 Router")

    def test_ownership_denied_for_other_customer(self):
        r = self.tools.get_order("4521", "CUST-002")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "ownership_denied")
        self.assertNotIn("order", r)

    def test_unknown_order(self):
        self.assertEqual(self.tools.get_order("9999", "CUST-001")["error"], "order_not_found")

    def test_account_hides_contact_pii(self):
        r = self.tools.get_account("CUST-001")
        self.assertTrue(r["ok"])
        self.assertNotIn("email", r["account"])
        self.assertNotIn("phone", r["account"])

    def test_create_ticket_and_escalate(self):
        t = self.tools.create_ticket("CUST-001", "refund", "late order", order_id="4521", amount=24.0)
        self.assertTrue(t["ok"])
        self.assertTrue(t["ticket"]["ticket_id"].startswith("T-"))
        e = self.tools.escalate_to_human("CUST-001", "angry")
        self.assertEqual(e["escalation"]["status"], "escalated")

    def test_unknown_tool(self):
        self.assertFalse(self.tools.call("nope", {})["ok"])


if __name__ == "__main__":
    unittest.main()
