"""Regression for selecting a Companion App device in Home Assistant."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from custom_components.frigate_session_manager import resolve_receipt_device
from custom_components.frigate_session_manager.receipt_shadow import ReceiptShadow


class ReceiptDeviceIdentityTests(unittest.TestCase):
    def test_registry_selection_matches_app_receipt(self):
        registry = Mock()
        registry.async_get.return_value = SimpleNamespace(
            identifiers={("mobile_app", "app-id"), ("other", "other-id")})
        shadow = ReceiptShadow()
        shadow.expected_device = resolve_receipt_device(registry, "registry-id")
        registry.async_get.assert_called_once_with("registry-id")
        shadow.observe_attempt({"attempt_id": "a", "tag": "t"}, now=100)
        receipt = {"receipt_attempt_id": "a", "tag": "t", "confirmation": True}
        self.assertFalse(shadow.observe_receipt(dict(receipt, device_id="registry-id"), now=101))
        self.assertTrue(shadow.observe_receipt(dict(receipt, device_id="app-id"), now=102))
        self.assertTrue(shadow.snapshot(103)["attempts"][0]["device_verified"])

    def test_unresolved_selection_never_verifies_receipt(self):
        registry = Mock()
        for device in (None, SimpleNamespace(identifiers={("other", "id")}),
                       SimpleNamespace(identifiers={("mobile_app", "a"), ("mobile_app", "b")})):
            registry.async_get.return_value = device
            shadow = ReceiptShadow()
            shadow.expected_device = resolve_receipt_device(registry, "selected")
            shadow.observe_attempt({"attempt_id": "a", "tag": "t"}, now=100)
            for identifier in ("", "a", None):
                self.assertFalse(shadow.observe_receipt({
                    "receipt_attempt_id": "a", "tag": "t", "confirmation": True,
                    "device_id": identifier}, now=101))
            self.assertEqual(shadow.snapshot(102)["counts"]["pending"], 1)

    def test_no_selection_is_optional(self):
        registry = Mock()
        self.assertIsNone(resolve_receipt_device(registry, None))
        registry.async_get.assert_not_called()
