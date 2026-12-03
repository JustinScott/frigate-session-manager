"""Frigate message adapter for the pure camera session engine.

Event timestamps order messages within each track; monotonic receipt timestamps
drive session expiry. Reviews are recorded for correlation, never used alone
as proof that a security notification is redundant.
"""
from dataclasses import dataclass, field
from math import isfinite

from .frigate_messages import ObjectUpdate, ReviewUpdate
from .session import CameraSession, Decision


@dataclass
class CameraState:
    session: CameraSession = field(default_factory=CameraSession)
    review_versions: dict[str, tuple[float, str, bool]] = field(default_factory=dict)
    max_history: int = 4096
    reliable: bool = True

    def _time(self, now: float) -> bool:
        if not isinstance(now, (int, float)) or not isfinite(now) or now < self.session.last_time:
            self.reliable = False
            return False
        return True

    def _degrade(self, now: float) -> None:
        self.reliable = False
        if self._time(now):
            self.session.set_health(False, now)

    def occupancy(self, occupied: bool | None, now: float) -> None:
        if not self._time(now):
            return
        self.session.observe_occupancy(occupied, now)

    def object_update(self, event: ObjectUpdate, now: float) -> bool:
        # Only people qualify as physical activity for the current live
        # notification contract. Keep parsing other labels for diagnostics.
        if event.label != "person":
            return False
        if not self._time(now):
            return False
        return True

    def review_update(self, event: ReviewUpdate, now: float) -> bool:
        if not isfinite(now) or now < self.session.last_time:
            return False
        previous = self.review_versions.get(event.review_id)
        if previous is not None:
            timestamp, severity, ended = previous
            if event.event_time < timestamp or ended:
                return False
            if event.event_time == timestamp:
                # A review's start_time stays fixed across severity changes.
                # Do not downgrade an alert if an older detect update arrives.
                if event.ended:
                    pass
                elif event.severity == severity:
                    return False
                elif severity == "alert" and event.severity != "alert":
                    return False
        if previous is None and len(self.review_versions) >= self.max_history:
            self.review_versions.pop(next(iter(self.review_versions)))
        self.review_versions[event.review_id] = (event.event_time, event.severity, event.ended)
        return True

    def advise(self, now: float) -> Decision:
        if not self.reliable or not self._time(now):
            return Decision.UNKNOWN
        return self.session.advise(now)


@dataclass
class SessionManager:
    cameras: dict[str, CameraState] = field(default_factory=dict)
    timeout: float = 120

    def camera(self, name: str) -> CameraState:
        if name not in self.cameras:
            self.cameras[name] = CameraState(session=CameraSession(timeout=self.timeout))
        return self.cameras[name]

    def object_update(self, event: ObjectUpdate, now: float) -> bool:
        return self.camera(event.camera).object_update(event, now)

    def review_update(self, event: ReviewUpdate, now: float) -> bool:
        # Multi-camera reviews are correlated independently by camera.
        results = [self.camera(name).review_update(event, now) for name in event.cameras]
        return any(results)
