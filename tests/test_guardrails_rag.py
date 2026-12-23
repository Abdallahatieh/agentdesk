import unittest
from pathlib import Path

from agentdesk.guardrails import cap_refund, needs_escalation, redact_pii
from agentdesk.rag import PolicyIndex

POLICIES = Path(__file__).resolve().parent.parent / "data" / "policies"


class TestGuardrails(unittest.TestCase):
    def test_escalation_signals(self):
        self.assertEqual(needs_escalation("I will call my lawyer"), "lawyer")
        self.assertIsNotNone(needs_escalation("I am furious, get a manager"))
        self.assertIsNone(needs_escalation("Where is my order #4521?"))

    def test_refund_cap(self):
        self.assertEqual(cap_refund(100.0, 20.0), 20.0)
        self.assertEqual(cap_refund(10.0, 20.0), 10.0)

    def test_pii_redaction(self):
        out = redact_pii("mail me at sara.ahmed@example.com or +1-555-0101")
        self.assertNotIn("sara.ahmed@example.com", out)
        self.assertNotIn("555-0101", out)


class TestRAG(unittest.TestCase):
    def setUp(self):
        self.index = PolicyIndex(POLICIES)

    def test_refund_query_cites_refund_policy(self):
        hits = self.index.search("late delivery refund percent")
        self.assertTrue(hits)
        self.assertEqual(hits[0].source, "refund-policy.md")
        self.assertIn("20%", hits[0].snippet)

    def test_privacy_query_cites_privacy_policy(self):
        hits = self.index.search("privacy personal data third parties")
        self.assertEqual(hits[0].source, "privacy-policy.md")

    def test_empty_query(self):
        self.assertEqual(self.index.search(""), [])


if __name__ == "__main__":
    unittest.main()
