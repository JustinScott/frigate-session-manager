import unittest

from custom_components.frigate_session_manager.message_adapter import SessionManager
from custom_components.frigate_session_manager.reliability import Reliability
from custom_components.frigate_session_manager.session import Decision


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.manager = SessionManager(timeout=65)
        self.lifecycle = Reliability(self.manager, ["driveway", "garage"])

    def advice(self, now, camera="driveway"):
        return self.manager.camera(camera).advise(now)

    def ready(self):
        self.lifecycle.observe("driveway", True, 1)
        self.lifecycle.connection(True, 2)
        self.lifecycle.frigate("online", 3)

    def test_startup_requires_all_inputs(self):
        self.lifecycle.observe("driveway", True, 1)
        self.assertEqual(self.advice(1), Decision.UNKNOWN)
        self.lifecycle.connection(True, 2)
        self.assertEqual(self.advice(2), Decision.UNKNOWN)
        self.lifecycle.frigate("online", 3)
        self.assertEqual(self.advice(3), Decision.ALLOW)
        self.assertEqual(self.advice(3, "garage"), Decision.UNKNOWN)

    def test_disconnect_recovery_cannot_reuse_handoff(self):
        self.ready()
        session = self.manager.camera("driveway").session
        session.record_handoff(session.started, 4)
        self.assertEqual(self.advice(4), Decision.REDUNDANT)
        self.lifecycle.connection(False, 5)
        self.assertEqual(self.advice(5), Decision.UNKNOWN)
        self.lifecycle.connection(True, 6)
        self.assertEqual(self.advice(6), Decision.UNKNOWN)
        self.lifecycle.frigate("online", 7)
        self.assertEqual(self.advice(7), Decision.ALLOW)

    def test_frigate_restart_and_unknown_occupancy(self):
        self.ready()
        self.lifecycle.frigate("offline", 4)
        self.assertEqual(self.advice(4), Decision.UNKNOWN)
        self.lifecycle.frigate("online", 5)
        self.assertEqual(self.advice(5), Decision.ALLOW)
        self.lifecycle.observe("driveway", None, 6)
        self.assertEqual(self.advice(6), Decision.UNKNOWN)
        self.lifecycle.observe("driveway", True, 7)
        self.assertEqual(self.advice(7), Decision.ALLOW)

    def test_engine_fault_is_not_cleared_by_heartbeat(self):
        self.ready()
        self.manager.camera("driveway").reliable = False
        self.lifecycle.reconcile(4)
        self.lifecycle.reconcile(5)
        self.assertEqual(self.advice(5), Decision.UNKNOWN)
        self.lifecycle.connection(False, 6)
        self.lifecycle.connection(True, 7)
        self.lifecycle.frigate("online", 8)
        self.assertEqual(self.advice(8), Decision.ALLOW)
