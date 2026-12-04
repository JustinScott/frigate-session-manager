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

    def test_successful_notification_handoff_suppresses_repeat(self):
        """Only confirmed successful service handoff may suppress another alert."""
        session_id = self.s.started
        self.assertEqual(self.s.advise(3), Decision.ALLOW)
        self.s.record_handoff(session_id, 4)
        self.assertEqual(self.s.advise(5), Decision.REDUNDANT)

    def test_failed_notification_handoff_keeps_retry_eligible(self):
        """A failed notification attempt must never be mistaken for success."""
        self.assertEqual(self.s.advise(3), Decision.ALLOW)
        # The notification service raises or rejects the request: no success
        # confirmation is recorded, and the next eligible alert must be allowed.
        self.assertEqual(self.s.advise(4), Decision.ALLOW)
        self.assertEqual(self.s.advise(30), Decision.ALLOW)

    def test_delayed_success_confirmation_only_suppresses_after_handoff(self):
        """While service completion is pending, repeats remain eligible."""
        session_id = self.s.started
        self.assertEqual(self.s.advise(3), Decision.ALLOW)
        self.assertEqual(self.s.advise(4), Decision.ALLOW)
        self.s.record_handoff(session_id, 5)
        self.assertEqual(self.s.advise(6), Decision.REDUNDANT)

    def test_old_success_confirmation_cannot_suppress_new_session(self):
        """A delayed success from a prior session must not lock a new one."""
        previous_session = self.s.started
        self.assertEqual(self.s.advise(3), Decision.ALLOW)
        self.s.observe_occupancy(False, 10)
        self.s.tick(75)
        self.s.observe_occupancy(True, 76)
        self.assertEqual(self.s.advise(77), Decision.ALLOW)
        self.s.record_handoff(previous_session, 78)
        self.assertEqual(self.s.advise(79), Decision.ALLOW)

    def test_no_suppression_without_handoff_across_person_id_changes(self):
        """Person-ID churn must not turn an attempted delivery into success."""
        self.assertEqual(self.s.advise(3), Decision.ALLOW)
        self.assertEqual(self.s.advise(7), Decision.ALLOW)

    def test_continuous_activity(self):
        self.handoff()
        self.s.tick(1800)
        # Continuous occupancy must suppress repeat notifications even when
        # tracked object IDs change and a long time has elapsed.
        self.assertEqual(self.s.advise(1801), Decision.REDUNDANT)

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

    def test_driveway_stuck_track_does_not_block_expiration(self):
        self.s.observe_occupancy(False, 10)
        self.s.tick(74)
        self.assertIsNotNone(self.s.started)
        self.s.tick(75)
        self.assertIsNone(self.s.started)

    def test_new_track_while_vacant_does_not_extend_activity(self):
        self.s.observe_occupancy(False, 10)
        self.s.tick(75)
        self.assertIsNone(self.s.started)

    def test_vacancy_timeout_starts_when_occupancy_turns_off(self):
        self.s.observe_occupancy(False, 55)
        self.s.tick(119)
        self.assertIsNotNone(self.s.started)
        self.s.tick(120)
        self.assertIsNone(self.s.started)

    def test_vacancy_flicker_keeps_session(self):
        self.s.observe_occupancy(False, 10)
        self.s.observe_occupancy(True, 20)
        self.s.observe_occupancy(False, 25)
        self.s.tick(89)
        self.assertIsNotNone(self.s.started)
        self.s.tick(90)
        self.assertIsNone(self.s.started)

    def test_unknown_occupancy_invalidates_session(self):
        self.s.observe_occupancy(None, 10)
        self.s.tick(1000)
        self.assertIsNone(self.s.started)
        self.assertEqual(self.s.advise(1001), Decision.UNKNOWN)

    def test_unknown_and_health_loss(self):
        self.handoff()
        self.s.observe_occupancy(None, 4)
        self.assertEqual(self.s.advise(5), Decision.UNKNOWN)
        self.s.observe_occupancy(True, 6)
        self.assertEqual(self.s.advise(7), Decision.ALLOW)
        self.s.set_health(False, 8)
        self.assertEqual(self.s.advise(9), Decision.UNKNOWN)

    def test_receipt_during_vacancy_preserves_confirmation(self):
        old = self.s.started
        self.s.observe_occupancy(False, 10)
        self.s.record_handoff(old, 30)
        self.assertEqual(self.s.advise(31), Decision.ALLOW)
        self.s.observe_occupancy(True, 60)
        self.assertEqual(self.s.advise(61), Decision.REDUNDANT)

    def test_receipt_at_vacancy_deadline_cannot_suppress(self):
        old = self.s.started
        self.s.observe_occupancy(False, 10)
        self.s.record_handoff(old, 75)
        self.s.observe_occupancy(True, 76)
        self.assertEqual(self.s.advise(77), Decision.ALLOW)

    def test_late_handoff(self):
        old = self.s.started
        self.s.observe_occupancy(False, 4)
        self.s.tick(69)  # The old session must expire before the new occupancy.
        self.s.observe_occupancy(True, 70)
        self.s.record_handoff(old, 71)
        self.assertEqual(self.s.advise(72), Decision.ALLOW)

    def test_outage_invalidates_old_confirmation(self):
        self.handoff()
        old = self.s.started
        self.s.set_health(False, 4)
        self.assertEqual(self.s.advise(5), Decision.UNKNOWN)
        self.s.set_health(True, 6)
        self.s.observe_occupancy(True, 7)
        self.s.record_handoff(old, 8)
        self.assertEqual(self.s.advise(9), Decision.ALLOW)

    def test_unknown_occupancy_invalidates_old_confirmation(self):
        old = self.s.started
        self.s.observe_occupancy(None, 4)
        self.s.observe_occupancy(True, 5)
        self.s.record_handoff(old, 6)
        self.assertEqual(self.s.advise(7), Decision.ALLOW)

    def test_stale_receipt(self):
        self.handoff()
        self.s.tick(10)
        self.assertEqual(self.s.advise(9), Decision.UNKNOWN)

    def test_live_reset_deadline_is_based_on_continuous_vacancy(self):
        """External contract: no early expiry, eventual rearm at the deadline."""
        cases = (
            # vacancy, preceding activity (does not reset vacancy clock), expected deadline
            (10, 2, 75),
            (55, 50, 120),
            (25, 20, 90),
        )
        for vacancy, activity, deadline in cases:
            with self.subTest(vacancy=vacancy, activity=activity):
                session = CameraSession(timeout=65)
                session.set_health(True, 1)
                session.observe_occupancy(True, 2)
                if activity > 2:
                    session.observe_occupancy(True, activity)
                session.record_handoff(session.started, activity)
                session.observe_occupancy(False, vacancy)
                # The session boundary is itself part of the expiration contract.
                session.tick(deadline - 0.001)
                self.assertIsNotNone(session.started, "Must not expire early")
                session.tick(deadline)
                self.assertIsNone(session.started, "Must expire at the deadline")
                session.observe_occupancy(True, deadline + 1)
                self.assertEqual(session.advise(deadline + 2), Decision.ALLOW,
                                 "Reoccupancy after the deadline must rearm")

                # Independent counterexample: a return before the deadline
                # preserves the prior notification handoff.
                flicker = CameraSession(timeout=65)
                flicker.set_health(True, 1)
                flicker.observe_occupancy(True, 2)
                if activity > 2:
                    flicker.observe_occupancy(True, activity)
                flicker.record_handoff(flicker.started, activity)
                flicker.observe_occupancy(False, vacancy)
                flicker.observe_occupancy(True, deadline - 0.5)
                self.assertEqual(flicker.advise(deadline + 1), Decision.REDUNDANT,
                                 "Returning before the deadline must not rearm")

    def test_conflicting_vacancy(self):
        self.handoff()
        self.s.observe_occupancy(False, 5)
        self.s.tick(69)
        self.assertIsNotNone(self.s.started)
        # The track remains present, but vacancy plus inactivity expires.
        self.s.tick(70)
        self.assertIsNone(self.s.started)
        self.assertEqual(self.s.advise(71), Decision.ALLOW)


if __name__ == '__main__':
    unittest.main()
