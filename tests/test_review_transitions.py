"""Regression tests for Frigate review severity transitions."""
import unittest

from custom_components.frigate_session_manager.frigate_messages import normalize_review
from custom_components.frigate_session_manager.message_adapter import SessionManager
from custom_components.frigate_session_manager.shadow_capture import ShadowCollector
from custom_components.frigate_session_manager.session import Decision


def review(kind, severity, start=10, end=None):
    return normalize_review({"type": kind, "after": {
        "id": "review-1", "camera": "driveway", "severity": severity,
        "start_time": start, "end_time": end}})


class ReviewTransitionTests(unittest.TestCase):
    def test_detect_to_alert_same_start_time(self):
        manager = SessionManager()
        self.assertTrue(manager.review_update(review("new", "detection"), 1))
        self.assertTrue(manager.review_update(review("update", "alert"), 2))
        self.assertFalse(manager.review_update(review("update", "alert"), 3))
        self.assertFalse(manager.review_update(review("update", "detection"), 4))
        self.assertTrue(manager.review_update(review("end", "alert", end=20), 5))
        self.assertFalse(manager.review_update(review("update", "alert"), 6))

    def test_shadow_never_suppresses_review(self):
        collector = ShadowCollector()

        def raw(kind, severity):
            return {"type": kind, "after": {
                "id": "review-1", "camera": "driveway",
                "severity": severity, "start_time": 10}}

        results = collector.replay([
            ("frigate/reviews", raw("new", "detection"), 1),
            ("frigate/reviews", raw("update", "alert"), 2),
            ("frigate/reviews", raw("update", "alert"), 3),
        ])
        self.assertEqual([result.accepted for result in results], [True, True, False])
        self.assertTrue(all(result.decision == Decision.UNKNOWN for result in results))


if __name__ == "__main__":
    unittest.main()
