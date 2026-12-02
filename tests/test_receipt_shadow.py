"""Behavioral contract: receipt shadow never authorizes suppression."""
import unittest
from custom_components.frigate_session_manager.receipt_shadow import ReceiptShadow

class ReceiptShadowTests(unittest.TestCase):
    def setUp(self):
        self.shadow = ReceiptShadow(timeout=60)
        self.attempt = {"attempt_id": "a1", "tag": "unique-1", "camera": "driveway", "session_id": "s1"}

    def test_receipt_correlates_to_attempt(self):
        self.assertTrue(self.shadow.observe_attempt(self.attempt, now=100))
        self.assertTrue(self.shadow.observe_receipt({"receipt_attempt_id": "a1", "tag": "unique-1", "confirmation": "true"}, now=105))
        result = self.shadow.snapshot(now=106)
        self.assertEqual(result["counts"]["confirmed"], 1)
        self.assertEqual(result["attempts"][0]["latency_seconds"], 5)

    def test_service_submission_without_receipt_times_out(self):
        self.shadow.observe_attempt(self.attempt, now=100)
        self.assertEqual(self.shadow.snapshot(now=159)["counts"]["pending"], 1)
        self.assertEqual(self.shadow.snapshot(now=160)["counts"]["timed_out"], 1)

    def test_late_receipt_is_recorded_without_reclassifying_as_on_time(self):
        self.shadow.observe_attempt(self.attempt, now=100)
        self.shadow.snapshot(now=160)
        self.shadow.observe_receipt({"receipt_attempt_id": "a1", "tag": "unique-1", "confirmation": "true"}, now=595)
        self.assertEqual(self.shadow.snapshot(now=596)["counts"]["confirmed_late"], 1)

    def test_unmatched_and_duplicate_receipts_do_not_create_attempts(self):
        self.assertFalse(self.shadow.observe_receipt({"tag": "unknown"}, now=100))
        self.shadow.observe_attempt(self.attempt, now=101)
        self.assertTrue(self.shadow.observe_receipt({"receipt_attempt_id": "a1", "tag": "unique-1", "confirmation": "true"}, now=102))
        self.assertFalse(self.shadow.observe_receipt({"receipt_attempt_id": "a1", "tag": "unique-1", "confirmation": "true"}, now=103))
        snapshot = self.shadow.snapshot(now=104)
        self.assertEqual(snapshot["unmatched_receipts"], 1)
        self.assertEqual(snapshot["duplicate_receipts"], 1)
        self.assertEqual(len(snapshot["attempts"]), 1)

    def test_shared_tag_does_not_confirm_another_attempt(self):
        self.shadow.observe_attempt({"attempt_id": "a1", "tag": "shared"}, now=100)
        self.shadow.observe_attempt({"attempt_id": "a2", "tag": "shared"}, now=101)
        self.assertTrue(self.shadow.observe_submission({"attempt_id": "a2", "tag": "shared"}))
        self.assertFalse(self.shadow.observe_receipt({"receipt_attempt_id": "a2", "tag": "wrong", "confirmation": "true"}, now=102))
        self.assertTrue(self.shadow.observe_receipt({"receipt_attempt_id": "a1", "tag": "shared", "confirmation": "true"}, now=103))
        records = self.shadow.snapshot(now=104)["attempts"]
        self.assertEqual(records[0]["status"], "confirmed")
        self.assertEqual(records[1]["status"], "pending")
        self.assertTrue(records[1]["submitted"])

    def test_missing_correlation_is_rejected(self):
        self.assertFalse(self.shadow.observe_attempt({"tag": "x", "camera": "driveway"}, now=1))
        self.assertEqual(len(self.shadow.snapshot(now=2)["attempts"]), 0)

    def test_old_session_receipt_does_not_confirm_new_session(self):
        self.shadow.observe_attempt(self.attempt, now=100)
        self.shadow.observe_attempt({"attempt_id": "a2", "tag": "unique-2", "camera": "driveway", "session_id": "s2"}, now=200)
        self.shadow.observe_receipt({"receipt_attempt_id": "a1", "tag": "unique-1", "confirmation": "true"}, now=201)
        records = self.shadow.snapshot(now=202)["attempts"]
        self.assertEqual(records[0]["status"], "confirmed_late")
        self.assertEqual(records[1]["status"], "pending")

if __name__ == "__main__":
    unittest.main()
