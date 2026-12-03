import unittest
from custom_components.frigate_session_manager.receipt_shadow import ReceiptShadow


class ReceiptStageTests(unittest.TestCase):
    def test_replacement_tag_does_not_hide_initial_failure(self):
        shadow = ReceiptShadow()
        for attempt, stage in (("first", "initial"), ("second", "update")):
            shadow.observe_attempt({"attempt_id": attempt, "tag": "review", "stage": stage}, now=100)
        shadow.observe_receipt({"receipt_attempt_id": "second", "tag": "review", "confirmation": True}, now=101)
        restored = ReceiptShadow()
        restored.restore(shadow.export(102), 103)
        rows = {a["stage"]: a["status"] for a in restored.snapshot(161)["attempts"]}
        self.assertEqual(rows, {"initial": "timed_out", "update": "confirmed"})

    def test_missing_or_invalid_stage_is_unknown(self):
        shadow = ReceiptShadow()
        shadow.observe_attempt({"attempt_id": "a", "tag": "t"}, now=100)
        shadow.observe_attempt({"attempt_id": "b", "tag": "t", "stage": "invalid"}, now=100)
        saved = shadow.export(101)
        del saved["attempts"][0]["stage"]
        restored = ReceiptShadow()
        restored.restore(saved, 102)
        self.assertEqual([a["stage"] for a in restored.snapshot(103)["attempts"]], ["unknown", "unknown"])
