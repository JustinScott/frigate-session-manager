"""Behavioral tests for Frigate-to-session adapter."""
import unittest

from custom_components.frigate_session_manager.frigate_messages import normalize_object, normalize_review
from custom_components.frigate_session_manager.message_adapter import SessionManager
from custom_components.frigate_session_manager.session import Decision


def obj(kind, stamp, track="a", camera="driveway"):
    return normalize_object({"type": kind, "after": {
        "camera": camera, "id": track, "frame_time": stamp,
        "end_time": stamp if kind == "end" else None,
        "current_zones": ["yard_driveway"], "label": "person"}})


def review(kind, stamp, rid="r1"):
    return normalize_review({"type": kind, "after": {
        "id": rid, "camera": "driveway", "severity": "alert",
        "start_time": stamp, "end_time": stamp if kind == "end" else None}})


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.manager = SessionManager(timeout=120)
        self.camera = self.manager.camera("driveway")
        self.camera.session.set_health(True, 1)
        self.camera.occupancy(True, 2)

    def test_duplicate_and_stale_object_update(self):
        self.assertTrue(self.manager.object_update(obj("new", 10), 3))
        self.assertFalse(self.manager.object_update(obj("new", 10), 4))
        self.assertTrue(self.manager.object_update(obj("end", 20), 5))
        self.assertFalse(self.manager.object_update(obj("update", 15), 6))
        self.assertFalse(self.manager.object_update(obj("new", 20), 7))
        self.assertNotIn("a", self.camera.session.tracks)

    def test_review_does_not_end_session_or_authorize_suppression(self):
        self.assertTrue(self.manager.review_update(review("new", 10), 3))
        self.assertFalse(self.manager.review_update(review("new", 10), 4))
        self.assertTrue(self.manager.review_update(review("end", 20), 5))
        self.assertFalse(self.manager.review_update(review("update", 15), 6))
        self.assertEqual(self.camera.advise(7), Decision.ALLOW)
        self.assertIsNotNone(self.camera.session.started)

    def test_multiple_tracks_share_camera_session(self):
        self.manager.object_update(obj("new", 10, "a"), 3)
        self.manager.object_update(obj("new", 11, "b"), 4)
        started = self.camera.session.started
        self.camera.session.record_handoff(started, 5)
        self.assertEqual(self.camera.advise(6), Decision.REDUNDANT)
        self.assertEqual(len(self.camera.session.tracks), 2)

    def test_delayed_object_updates_do_not_resurrect_expired_session(self):
        self.manager.object_update(obj("new", 10), 3)
        self.camera.occupancy(False, 10)
        self.manager.object_update(obj("update", 20), 80)
        self.camera.session.tick(130)
        self.assertIsNone(self.camera.session.started)
        self.assertFalse(self.camera.session.tracks)
        # The same ID may still receive frames, but cannot restart a session.
        self.manager.object_update(obj("update", 21), 131)
        self.assertIsNone(self.camera.session.started)
        # A real new occupancy transition is qualifying activity.
        self.camera.occupancy(True, 132)
        self.assertIsNotNone(self.camera.session.started)

    def test_vehicle_does_not_extend_person_session(self):
        self.manager.object_update(obj("new", 10, "person"), 3)
        self.camera.occupancy(False, 10)
        vehicle = normalize_object({"type": "new", "after": {
            "camera": "driveway", "id": "vehicle", "label": "car",
            "frame_time": 20, "current_zones": ["yard_driveway"]}})
        self.assertTrue(self.manager.object_update(vehicle, 100))
        self.camera.session.tick(130)
        self.assertIsNone(self.camera.session.started)

    def test_missing_object_label_fails_open_at_parser(self):
        from custom_components.frigate_session_manager.frigate_messages import InvalidMessage
        with self.assertRaises(InvalidMessage):
            normalize_object({"type": "new", "after": {
                "camera": "driveway", "id": "unknown", "frame_time": 10}})

    def test_history_overflow_fails_open(self):
        self.camera.max_history = 1
        self.manager.object_update(obj("new", 10, "a"), 3)
        self.manager.object_update(obj("new", 11, "b"), 4)
        self.assertEqual(self.camera.advise(5), Decision.UNKNOWN)

    def test_unknown_occupancy_never_suppresses(self):
        self.manager.object_update(obj("new", 10), 3)
        self.camera.session.record_handoff(self.camera.session.started, 4)
        self.camera.occupancy(None, 5)
        self.assertEqual(self.camera.advise(6), Decision.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
