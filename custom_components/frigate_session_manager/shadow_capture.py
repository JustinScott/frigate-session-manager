"""Read-only MQTT capture/replay boundary for shadow evaluation.

The Home Assistant integration can pass MQTT payloads to this collector.
It never publishes, changes notification decisions, or writes raw payloads.
"""
from collections import deque
from dataclasses import dataclass, field
from math import isfinite
from typing import Any

from .frigate_messages import InvalidMessage, normalize_object, normalize_review
from .message_adapter import SessionManager
from .session import Decision


@dataclass(frozen=True)
class ShadowObservation:
    topic: str
    camera: str | None
    accepted: bool
    decision: Decision
    reason: str


@dataclass
class ShadowCollector:
    manager: SessionManager = field(default_factory=SessionManager)
    observations: deque[ShadowObservation] = field(default_factory=lambda: deque(maxlen=512))

    def ingest(self, topic: str, payload: bytes | str | dict[str, Any], now: float) -> ShadowObservation:
        """Ingest only known Frigate topics, using monotonic receipt time.

        Unknown/invalid payloads are not recorded verbatim. The collector
        intentionally does not mark MQTT healthy or record a notification handoff.
        """
        if not isinstance(now, (int, float)) or isinstance(now, bool) or not isfinite(now) or now < 0:
            result = ShadowObservation(topic, None, False, Decision.UNKNOWN, "invalid_receipt_time")
        else:
            try:
                if topic == "frigate/events":
                    event = normalize_object(payload)
                    state = self.manager.camera(event.camera)
                    accepted = state.object_update(event, now)
                    result = ShadowObservation(topic, event.camera, accepted, state.advise(now),
                                               "object_applied" if accepted else "object_ignored")
                elif topic == "frigate/reviews":
                    event = normalize_review(payload)
                    accepted = self.manager.review_update(event, now)
                    # A review spanning cameras is never safe to suppress as one decision.
                    result = ShadowObservation(topic, event.cameras[0] if len(event.cameras) == 1 else None,
                                               accepted, Decision.UNKNOWN, "review_observed")
                else:
                    result = ShadowObservation(topic, None, False, Decision.UNKNOWN, "unsupported_topic")
            except (InvalidMessage, TypeError, ValueError):
                result = ShadowObservation(topic, None, False, Decision.UNKNOWN, "invalid_payload")
        self.observations.append(result)
        return result

    def observe_occupancy(self, camera: str, occupied: bool | None, now: float) -> None:
        """Apply HA occupancy without assuming the MQTT connection is healthy."""
        self.manager.camera(camera).occupancy(occupied, now)

    def mark_unhealthy(self, now: float) -> None:
        """Invalidate all known cameras after a connection or integration fault."""
        for state in self.manager.cameras.values():
            state.session.set_health(False, now)

    def diagnostics(self, now: float) -> dict[str, Any]:
        """Bounded, non-sensitive snapshot; no raw payloads or track IDs."""
        return {
            "observation_count": len(self.observations),
            "cameras": {
                name: {
                    "occupancy": state.session.occupancy,
                    "healthy": state.session.healthy,
                    "decision": state.advise(now).value,
                    "active": state.session.started is not None,
                    "tracks": len(state.session.tracks),
                }
                for name, state in self.manager.cameras.items()
            },
        }

    def replay(self, messages: list[tuple[str, bytes | str | dict[str, Any], float]]) -> list[ShadowObservation]:
        return [self.ingest(topic, payload, now) for topic, payload, now in messages]
