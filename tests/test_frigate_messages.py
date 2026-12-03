"""Behavioral contract for Frigate MQTT payload normalization."""
import json
import unittest

from custom_components.frigate_session_manager.frigate_messages import (
    InvalidMessage, normalize_object, normalize_review,
)


class MessageTests(unittest.TestCase):
    def test_object_lifecycle_and_zones(self):
        base = {"camera": "driveway", "id": "track-1", "frame_time": 10.0,
                "current_zones": ["sidewalk", "yard_driveway"], "label": "person"}
        for kind, active in (("new", True), ("update", True), ("end", False)):
            with self.subTest(kind=kind):
                item = normalize_object(json.dumps({"type": kind, "after": base}))
                self.assertEqual(item.camera, "driveway")
                self.assertEqual(item.label, "person")
                self.assertEqual(item.track_id, "track-1")
                self.assertEqual(item.active, active)
                self.assertEqual(item.zones, frozenset(base["current_zones"]))

    def test_review_lifecycle(self):
        after = {"id": "review-1", "camera": "garage", "severity": "alert",
                 "start_time": 10.0, "end_time": 20.0}
        self.assertFalse(normalize_review({"type": "new", "after": after}).ended)
        end = normalize_review({"type": "end", "after": after})
        self.assertTrue(end.ended)
        self.assertEqual(end.event_time, 20.0)
        self.assertEqual(end.cameras, ("garage",))

    def test_reject_untrusted_payloads(self):
        cases = [
            (normalize_object, {"type": "new", "after": {"id": "x", "camera": "driveway", "frame_time": float("nan")}}),
            (normalize_object, {"type": "update", "after": {"id": "x", "camera": "driveway", "frame_time": 1, "current_zones": "yard"}}),
            (normalize_object, {"type": "end", "after": {"id": "x", "camera": "driveway"}}),
            (normalize_review, {"type": "new", "after": {"id": "x", "camera": "garage", "start_time": 1}}),
            (normalize_review, {"type": "update", "after": {"id": "x", "camera": "garage", "severity": "alert", "start_time": -1}}),
            (normalize_review, b"not json"),
            (normalize_review, b"x" * 65537),
        ]
        for parse, payload in cases:
            with self.subTest(payload=str(payload)[:50]):
                with self.assertRaises(InvalidMessage):
                    parse(payload)


if __name__ == "__main__":
    unittest.main()
