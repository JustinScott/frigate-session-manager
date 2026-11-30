"""Behavioral checks for occupancy, health, and privacy-safe diagnostics."""
import unittest

from custom_components.frigate_session_manager.shadow_capture import ShadowCollector
from custom_components.frigate_session_manager.session import Decision


class ShadowHealthTests(unittest.TestCase):
    def test_occupancy_alone_never_proves_mqtt_health(self):
        collector = ShadowCollector()
        collector.observe_occupancy("driveway", True, 1)
        state = collector.manager.camera("driveway")
        self.assertEqual(state.advise(2), Decision.UNKNOWN)
        self.assertFalse(state.session.healthy)

    def test_unknown_occupancy_fails_open(self):
        collector = ShadowCollector()
        state = collector.manager.camera("driveway")
        state.session.set_health(True, 1)
        collector.observe_occupancy("driveway", True, 2)
        state.session.record_handoff(state.session.started, 3)
        self.assertEqual(state.advise(4), Decision.REDUNDANT)
        collector.observe_occupancy("driveway", None, 5)
        self.assertEqual(state.advise(6), Decision.UNKNOWN)

    def test_connection_fault_invalidates_handoff(self):
        collector = ShadowCollector()
        state = collector.manager.camera("driveway")
        state.session.set_health(True, 1)
        collector.observe_occupancy("driveway", True, 2)
        state.session.record_handoff(state.session.started, 3)
        collector.mark_unhealthy(4)
        self.assertEqual(state.advise(5), Decision.UNKNOWN)
        self.assertFalse(state.session.notified)

    def test_diagnostics_exclude_tracking_identifiers(self):
        collector = ShadowCollector()
        collector.observe_occupancy("driveway", True, 1)
        data = collector.diagnostics(2)
        self.assertEqual(data["cameras"]["driveway"]["occupancy"], True)
        self.assertNotIn("track_id", str(data))
        self.assertEqual(data["cameras"]["driveway"]["decision"], "unknown")


if __name__ == "__main__":
    unittest.main()
