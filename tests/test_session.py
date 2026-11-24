import unittest
from custom_components.frigate_session_manager.session import CameraSession, Decision


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.s = CameraSession(timeout=65)
        self.s.set_health(True, 1)
        self.s.observe_occupancy(True, 2)

    def handoff(self):
        self.s.record_handoff(self.s.started, 3)

    def test_first_alert_and_failed_delivery(self):
        self.assertEqual(self.s.advise(3), Decision.ALLOW)
        self.assertEqual(self.s.advise(4), Decision.ALLOW)

    def test_continuous_activity(self):
        self.handoff()
        self.s.observe_track('a', True, frozenset({'yard'}), 4)
        self.s.observe_track('b', True, frozenset({'door'}), 5)
        self.s.tick(1800)
        self.assertEqual(self.s.advise(1801), Decision.REDUNDANT)
        self.assertEqual(self.s.started, 2)

    def test_flicker_and_expiration(self):
        self.handoff()
        self.s.observe_occupancy(False, 10)
        self.s.observe_occupancy(True, 15)
        self.assertEqual(self.s.advise(16), Decision.REDUNDANT)
        self.s.observe_occupancy(False, 20)
        self.s.tick(84)
        self.assertIsNotNone(self.s.started)
        self.s.tick(85)
        self.assertIsNone(self.s.started)
        self.s.observe_occupancy(True, 86)
        self.assertEqual(self.s.advise(87), Decision.ALLOW)

    def test_unknown_and_health_loss(self):
        self.handoff()
        self.s.observe_occupancy(None, 4)
        self.assertEqual(self.s.advise(5), Decision.UNKNOWN)
        self.s.observe_occupancy(True, 6)
        self.assertEqual(self.s.advise(7), Decision.ALLOW)
        self.s.set_health(False, 8)
        self.assertEqual(self.s.advise(9), Decision.UNKNOWN)

    def test_late_handoff(self):
        old = self.s.started
        self.s.observe_occupancy(False, 4)
        self.s.observe_occupancy(True, 70)
        self.s.record_handoff(old, 71)
        self.assertEqual(self.s.advise(72), Decision.ALLOW)

    def test_stale_receipt(self):
        self.handoff()
        self.s.tick(10)
        self.assertEqual(self.s.advise(9), Decision.UNKNOWN)

    def test_track_overflow_fails_open(self):
        self.s.max_tracks = 1
        self.handoff()
        self.s.observe_track('a', True, frozenset(), 4)
        self.s.observe_track('b', True, frozenset(), 5)
        self.assertEqual(self.s.advise(6), Decision.UNKNOWN)

    def test_conflicting_vacancy(self):
        self.handoff()
        self.s.observe_track('a', True, frozenset(), 4)
        self.s.observe_occupancy(False, 5)
        self.s.tick(100)
        self.assertEqual(self.s.advise(101), Decision.ALLOW)
        self.s.observe_track('a', False, frozenset(), 102)
        self.s.tick(167)
        self.assertIsNone(self.s.started)


if __name__ == '__main__':
    unittest.main()
