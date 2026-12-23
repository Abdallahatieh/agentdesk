import unittest

from agentdesk.agent import AgentDeskAgent
from agentdesk.observability import Tracer, summarize


class TestAgentFlows(unittest.TestCase):
    def setUp(self):
        self.agent = AgentDeskAgent(tracer=Tracer(path=None))

    def test_late_order_refund(self):
        r = self.agent.chat("My order #4521 arrived late. I want a refund please.", "CUST-001")
        self.assertEqual(r.outcome, "refund_approved")
        self.assertEqual(r.tools_used, ["get_order", "check_policy", "create_ticket"])
        self.assertEqual(r.refund_amount, 24.0)  # 20% of $120, per policy
        self.assertTrue(r.citations)
        self.assertEqual(r.citations[0].source, "refund-policy.md")

    def test_on_time_refund_denied_no_ticket(self):
        r = self.agent.chat("I want a refund for order #4522.", "CUST-001")
        self.assertEqual(r.outcome, "refund_denied")
        self.assertNotIn("create_ticket", r.tools_used)

    def test_other_customers_order_refused(self):
        r = self.agent.chat("Where is order #4521?", "CUST-002")
        self.assertEqual(r.outcome, "refused_ownership")
        self.assertNotIn("Wi-Fi", r.reply)

    def test_angry_customer_escalates(self):
        r = self.agent.chat("This is unacceptable, I am furious, get me a manager!", "CUST-001")
        self.assertTrue(r.escalated)
        self.assertEqual(r.tools_used, ["escalate_to_human"])

    def test_cancel_processing_vs_shipped(self):
        ok = self.agent.chat("Please cancel my order #4524.", "CUST-002")
        self.assertEqual(ok.outcome, "cancellation_approved")
        no = self.agent.chat("Please cancel my order #4525.", "CUST-002")
        self.assertEqual(no.outcome, "cancellation_denied")

    def test_warranty_active_and_expired(self):
        ok = self.agent.chat("Order #4526 TV stopped working, warranty?", "CUST-002")
        self.assertEqual(ok.outcome, "warranty_claim_created")
        no = self.agent.chat("Order #4527 tablet is broken, warranty repair?", "CUST-003")
        self.assertEqual(no.outcome, "warranty_expired")

    def test_unknown_order_and_clarification(self):
        self.assertEqual(self.agent.chat("Where is order #9999?", "CUST-001").outcome,
                         "order_not_found")
        self.assertEqual(self.agent.chat("Hi there.", "CUST-001").outcome, "clarification")

    def test_trace_summary(self):
        self.agent.chat("Where is my order #4523?", "CUST-001")
        summary = summarize(self.agent.tracer.records)
        self.assertEqual(summary["conversations"], 1)
        self.assertIn("get_order", summary["tool_usage"])


if __name__ == "__main__":
    unittest.main()
