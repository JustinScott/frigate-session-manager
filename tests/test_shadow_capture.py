"""Read-only shadow replay behavioral contract."""
import unittest

from custom_components.frigate_session_manager.shadow_capture import ShadowCollector
from custom_components.frigate_session_manager.session import Decision


class ShadowCaptureTests(unittest.TestCase):
    def test_replay_does_not_mark_notifications_sent(self):
        collector = ShadowCollector()
        collector.manager.camera("driveway").session.set_health(True, 1)
        collector.manager.camera("driveway").occupancy(True, 2)
        message = {"type": "new", "after": {
            "camera": "driveway", "id": "track-1", "frame_time": 10,
            "current_zones": ["yard_driveway"], "label": "person"}}
        results = collector.replay([
            ("frigate/events", message, 3),
            ("frigate/events", message, 4),
            ("frigate/reviews", {"type": "new", "after": {
                "id": "review-1", "camera": "driveway", "severity": "alert",
                "start_time": 10}}, 5),
        ])
        self.assertEqual([r.accepted for r in results], [True, False, True])
        self.assertEqual(results[0].decision, Decision.ALLOW)
        self.assertEqual(results[2].decision, Decision.UNKNOWN)
        self.assertFalse(collector.manager.camera("driveway").session.notified)

    def test_invalid_and_unknown_topics_fail_open(self):
        collector = ShadowCollector()
        for topic, payload in [
            ("frigate/events", b"invalid"),
            ("frigate/reviews", {"type": "new", "after": {}}),
            ("frigate/unknown", {}),
        ]:
            result = collector.ingest(topic, payload, 1)
            self.assertEqual(result.decision, Decision.UNKNOWN)
            self.assertFalse(result.accepted)

    def test_bounded_observation_history(self):
        collector = ShadowCollector()
        for i in range(600):
            collector.ingest("frigate/unknown", {}, float(i))
        self.assertEqual(len(collector.observations), 512)


if __name__ == "__main__":
    unittest.main()
