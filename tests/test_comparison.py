"""Behavior-focused tests for read-only comparison."""
import unittest
from custom_components.frigate_session_manager.comparison import Comparison

class ComparisonTests(unittest.TestCase):
    def test_counts_existing_lock_and_incremental_suppression(self):
        c = Comparison()
        self.assertTrue(c.capture({"camera": "driveway", "review_id": "a", "locked": False}, "allow", "s1"))
        self.assertTrue(c.capture({"camera": "driveway", "review_id": "b", "locked": True}, "redundant", "s1"))
        self.assertTrue(c.capture({"camera": "driveway", "review_id": "c", "locked": False}, "redundant", "s1"))
        c.attempt({"camera": "driveway", "notification_id": "a"})
        s = c.snapshot()
        self.assertEqual(s["baseline_would_send"], 2)
        self.assertEqual(s["integration_would_send"], 1)
        self.assertEqual(s["incremental_suppressions"], 1)
        self.assertEqual(s["actual_attempts_matched"], 1)

    def test_tag_correlation_and_compact_summary(self):
        c = Comparison()
        c.capture({"camera": "driveway", "review_id": "r1", "locked": False}, "allow", "s1")
        c.attempt({"camera": "driveway", "tag": "r1", "stage": "initial"})
        c.attempt({"camera": "driveway", "tag": "r1", "stage": "update"})
        s = c.snapshot(include_records=False)
        self.assertEqual(s["actual_attempts_matched"], 1)
        self.assertEqual(s["actual_initial_attempts"], 1)
        self.assertEqual(s["actual_update_attempts"], 1)
        self.assertEqual(s["reduction_percent"], 0)
        self.assertNotIn("records", s)

    def test_empty_denominator(self):
        self.assertIsNone(Comparison().snapshot(include_records=False)["reduction_percent"])

    def test_unknown_fails_open(self):
        c = Comparison()
        c.capture({"camera": "garage", "review_id": "a", "locked": True}, "unknown", "")
        self.assertEqual(c.snapshot()["additional_sends"], 1)

    def test_invalid_event_rejected(self):
        c = Comparison()
        self.assertFalse(c.capture({"camera": "driveway", "review_id": "a", "locked": "off"}, "allow", ""))
        self.assertEqual(c.snapshot()["count"], 0)

    def test_bounded(self):
        c = Comparison(max_records=1)
        c.capture({"camera": "office", "review_id": "a", "locked": False}, "allow", "")
        c.capture({"camera": "office", "review_id": "b", "locked": False}, "allow", "")
        self.assertEqual(c.snapshot()["count"], 1)

if __name__ == "__main__":
    unittest.main()
