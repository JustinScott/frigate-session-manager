import unittest
from custom_components.frigate_session_manager.receipt_shadow import ReceiptShadow, confirm_session
from custom_components.frigate_session_manager.message_adapter import CameraState
from custom_components.frigate_session_manager.session import Decision


class ReceiptSessionTests(unittest.TestCase):
    def test_receipt_policy(self):
        for stage, device, token, healthy, occupied, expected in (
            ("initial", "phone", "current", True, True, Decision.REDUNDANT),
            ("update", "phone", "current", True, True, Decision.ALLOW),
            ("unknown", "phone", "current", True, True, Decision.ALLOW),
            ("initial", "wrong", "current", True, True, Decision.ALLOW),
            ("initial", None, "current", True, True, Decision.ALLOW),
            ("initial", "phone", "old", True, True, Decision.ALLOW),
            ("initial", "phone", "", True, True, Decision.ALLOW),
            ("initial", "phone", "current", False, True, Decision.UNKNOWN),
            ("initial", "phone", "current", True, None, Decision.UNKNOWN),
            ("initial", "phone", "current", True, False, Decision.ALLOW),
        ):
            with self.subTest(stage=stage, device=device, token=token, healthy=healthy, occupied=occupied):
                state = CameraState()
                state.session.set_health(healthy, 1)
                state.occupancy(True, 2)
                receipts = ReceiptShadow()
                receipts.expected_device = "phone" if device is not None else None
                receipts.observe_attempt({"attempt_id": "a", "tag": "t", "stage": stage,
                                          "session_id": token}, now=100)
                state.occupancy(occupied, 3)
                self.assertNotEqual(state.advise(4), Decision.REDUNDANT)
                if receipts.observe_receipt({"receipt_attempt_id": "a", "tag": "t",
                                             "confirmation": True, "device_id": device}, now=101):
                    confirm_session(receipts.attempts["a"], state, "current", 5)
                self.assertEqual(state.advise(6), expected)

    def test_attempt_and_submission_without_receipt_do_not_confirm(self):
        state = CameraState()
        state.session.set_health(True, 1)
        state.occupancy(True, 2)
        receipts = ReceiptShadow()
        receipts.expected_device = "phone"
        receipts.observe_attempt({"attempt_id": "a", "tag": "t", "stage": "initial",
                                  "session_id": "current"}, now=100)
        receipts.observe_submission({"attempt_id": "a", "tag": "t"}, now=101)
        self.assertFalse(confirm_session(receipts.attempts["a"], state, "current", 3))
        self.assertEqual(state.advise(4), Decision.ALLOW)
