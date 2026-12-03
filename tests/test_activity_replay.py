"""Replay a camera visit using synthetic Frigate messages and receipt times."""
import unittest

from custom_components.frigate_session_manager.frigate_messages import normalize_object
from custom_components.frigate_session_manager.message_adapter import SessionManager
from custom_components.frigate_session_manager.session import Decision


def event(kind, timestamp):
    return normalize_object({"type": kind, "after": {
        "camera": "driveway", "id": "person-1", "frame_time": timestamp,
        "end_time": timestamp if kind == "end" else None,
        "current_zones": ["yard_driveway"], "label": "person"}})


class ActivityReplayTests(unittest.TestCase):
    def test_arrival_duplicates_departure_and_return(self):
        manager = SessionManager(timeout=120)
        camera = manager.camera("driveway")
        camera.session.set_health(True, 1)
        camera.occupancy(True, 2)
        self.assertEqual(camera.advise(3), Decision.ALLOW)
        camera.session.record_handoff(camera.session.started, 4)
        self.assertEqual(camera.advise(5), Decision.REDUNDANT)

        self.assertTrue(manager.object_update(event("new", 10), 6))
        self.assertTrue(manager.object_update(event("update", 15), 7))
        manager.object_update(event("update", 15), 8)
        self.assertEqual(camera.advise(8), Decision.REDUNDANT)
        self.assertTrue(manager.object_update(event("end", 20), 9))
        # Duplicate and stale frames are observations only; they cannot rearm.
        manager.object_update(event("update", 12), 10)
        self.assertEqual(camera.advise(10), Decision.REDUNDANT)

        camera.occupancy(False, 11)
        camera.session.tick(130)
        self.assertIsNotNone(camera.session.started)
        camera.session.tick(131)
        self.assertIsNone(camera.session.started)
        camera.occupancy(True, 132)
        self.assertEqual(camera.advise(133), Decision.ALLOW)

    def test_unknown_occupancy_fails_open_after_handoff(self):
        manager = SessionManager()
        camera = manager.camera("garage")
        camera.session.set_health(True, 1)
        camera.occupancy(True, 2)
        camera.session.record_handoff(camera.session.started, 3)
        camera.occupancy(None, 4)
        self.assertEqual(camera.advise(5), Decision.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
