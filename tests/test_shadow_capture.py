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
        # Read-only replay must not silently authorize suppression.
        self.assertEqual(collector.manager.camera("driveway").advise(6), Decision.ALLOW)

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

    def test_complete_occupancy_lifecycle_uses_external_decisions(self):
        """An old object ID must not prevent rearming after vacancy timeout."""
        collector = ShadowCollector()
        camera = collector.manager.camera("driveway")
        camera.session.set_health(True, 1)
        collector.observe_occupancy("driveway", True, 2)
        first = camera.session.started
        self.assertEqual(camera.advise(3), Decision.ALLOW)
        camera.session.record_handoff(first, 4)
        self.assertEqual(camera.advise(5), Decision.REDUNDANT)
        event = {"type": "new", "after": {
            "camera": "driveway", "id": "stuck", "frame_time": 10,
            "current_zones": ["yard_driveway"], "label": "person"}}
        self.assertTrue(collector.ingest("frigate/events", event, 6).accepted)
        collector.observe_occupancy("driveway", False, 10)
        for now in (30, 60, 100):
            event["type"] = "update"
            event["after"]["frame_time"] = now
            collector.ingest("frigate/events", event, now)
        # The intended contract expires at 130, despite ongoing object frames.
        camera.session.tick(129)
        self.assertTrue(collector.diagnostics(129)["cameras"]["driveway"]["active"])
        camera.session.tick(130)
        self.assertFalse(collector.diagnostics(130)["cameras"]["driveway"]["active"])
        collector.observe_occupancy("driveway", True, 131)
        self.assertEqual(camera.advise(132), Decision.ALLOW)

    def test_unknown_occupancy_prevents_redundant_advice(self):
        collector = ShadowCollector()
        camera = collector.manager.camera("driveway")
        camera.session.set_health(True, 1)
        collector.observe_occupancy("driveway", True, 2)
        camera.session.record_handoff(camera.session.started, 3)
        collector.observe_occupancy("driveway", None, 4)
        self.assertEqual(camera.advise(5), Decision.UNKNOWN)

    def test_bounded_observation_history(self):
        collector = ShadowCollector()
        for i in range(600):
            collector.ingest("frigate/unknown", {}, float(i))
        self.assertEqual(len(collector.observations), 512)


if __name__ == "__main__":
    unittest.main()
