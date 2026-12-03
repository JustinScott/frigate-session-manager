"""Validate and normalize Frigate MQTT object and review messages.

This boundary does not decide notification eligibility. Invalid messages are
rejected, not interpreted as evidence that an alert is redundant.
"""
from dataclasses import dataclass
from math import isfinite
from typing import Any
import json


class InvalidMessage(ValueError):
    """A Frigate message cannot be safely interpreted."""


@dataclass(frozen=True)
class ObjectUpdate:
    camera: str
    track_id: str
    active: bool
    zones: frozenset[str]
    event_time: float
    label: str | None = None


@dataclass(frozen=True)
class ReviewUpdate:
    review_id: str
    cameras: tuple[str, ...]
    severity: str
    event_time: float
    ended: bool


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise InvalidMessage("expected object")
    return value


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 256:
        raise InvalidMessage(f"invalid {field}")
    return value


def _timestamp(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
        raise InvalidMessage("invalid event timestamp")
    return float(value)


def _payload(payload: bytes | str | dict) -> dict:
    if isinstance(payload, bytes):
        if len(payload) > 65536:
            raise InvalidMessage("payload too large")
        try:
            payload = payload.decode("utf-8")
        except UnicodeError as exc:
            raise InvalidMessage("invalid encoding") from exc
    if isinstance(payload, str):
        if len(payload) > 65536:
            raise InvalidMessage("payload too large")
        try:
            payload = json.loads(payload)
        except ValueError as exc:
            raise InvalidMessage("invalid JSON") from exc
    return _object(payload)


def normalize_object(payload: bytes | str | dict) -> ObjectUpdate:
    """Parse Frigate frigate/events: before/after and new/update/end."""
    data = _payload(payload)
    kind = data.get("type")
    if kind not in ("new", "update", "end"):
        raise InvalidMessage("invalid object event type")
    after = _object(data.get("after"))
    before = data.get("before")
    if before is not None:
        _object(before)
    camera = _string(after.get("camera"), "camera")
    track_id = _string(after.get("id"), "track id")
    zones = after.get("current_zones", [])
    if not isinstance(zones, list) or len(zones) > 64 or any(not isinstance(z, str) or not z or len(z) > 128 for z in zones):
        raise InvalidMessage("invalid zones")
    timestamp = after.get("end_time") if kind == "end" else after.get("frame_time")
    if timestamp is None and kind == "end":
        timestamp = after.get("frame_time")
    label = after.get("label")
    if label is not None:
        label = _string(label, "object label")
    return ObjectUpdate(camera, track_id, kind != "end", frozenset(zones), _timestamp(timestamp), label)


def normalize_review(payload: bytes | str | dict) -> ReviewUpdate:
    """Parse Frigate frigate/reviews without treating review end as session end."""
    data = _payload(payload)
    kind = data.get("type")
    if kind not in ("new", "update", "end"):
        raise InvalidMessage("invalid review event type")
    after = _object(data.get("after"))
    review_id = _string(after.get("id"), "review id")
    cameras = after.get("camera")
    if isinstance(cameras, str):
        cameras = [cameras]
    if not isinstance(cameras, list) or not 1 <= len(cameras) <= 16:
        raise InvalidMessage("invalid cameras")
    cameras = tuple(_string(c, "camera") for c in cameras)
    severity = _string(after.get("severity"), "severity")
    timestamp = after.get("end_time") if kind == "end" else after.get("start_time")
    if timestamp is None:
        timestamp = after.get("start_time")
    return ReviewUpdate(review_id, cameras, severity, _timestamp(timestamp), kind == "end")
