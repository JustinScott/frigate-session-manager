"""Pure camera-session engine. All times are monotonic receipt times."""
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite


class Decision(str, Enum):
    ALLOW = 'allow'
    REDUNDANT = 'redundant'
    UNKNOWN = 'unknown'


@dataclass
class CameraSession:
    timeout: float = 120
    occupancy: bool | None = None
    started: float | None = None
    vacant_since: float | None = None
    last_activity: float | None = None
    last_time: float = 0
    notified: bool = False
    healthy: bool = False
    tracks: dict[str, frozenset[str]] = field(default_factory=dict)
    max_tracks: int = 128

    def __post_init__(self):
        if not isfinite(self.timeout) or self.timeout <= 0 or self.max_tracks < 1:
            raise ValueError('Invalid session limits')

    def _advance(self, now: float) -> bool:
        if not isfinite(now) or now < self.last_time:
            return False
        self.last_time = now
        if (self.started is not None and self.occupancy is False
                and self.vacant_since is not None
                and now - max(self.vacant_since, self.last_activity or 0) >= self.timeout):
            self.started = self.last_activity = None
            self.tracks.clear()  # Stale Frigate tracks must not hold the next session open.
            self.notified = False
        return True

    def _activity(self, now: float) -> None:
        if self.started is None:
            self.started = now
        self.last_activity = now

    def set_health(self, healthy: bool, now: float) -> None:
        if not self._advance(now):
            return
        self.healthy = healthy
        if not healthy:
            self.notified = False
            self.tracks.clear()
            self.occupancy = None
            self.vacant_since = None

    def observe_occupancy(self, occupied: bool | None, now: float) -> None:
        if not self._advance(now):
            return
        if occupied is False and self.occupancy is not False:
            self.vacant_since = now
        elif occupied is not False:
            self.vacant_since = None
        self.occupancy = occupied
        if occupied is True:
            self._activity(now)
        elif occupied is None:
            self.notified = False

    def observe_track(self, track_id: str, active: bool, zones: frozenset[str], now: float) -> None:
        if not self._advance(now):
            return
        if active:
            if track_id not in self.tracks and len(self.tracks) >= self.max_tracks:
                self.set_health(False, now)
                return
            is_new = track_id not in self.tracks
            self.tracks[track_id] = zones
            # Existing object frames are not new physical activity. Only a new
            # track while occupancy is on can extend the inactivity deadline.
            if is_new and self.occupancy is True:
                self._activity(now)
        elif track_id in self.tracks:
            del self.tracks[track_id]

    def tick(self, now: float) -> None:
        self._advance(now)

    def advise(self, now: float) -> Decision:
        if not self._advance(now) or not self.healthy or self.occupancy is None:
            return Decision.UNKNOWN
        # Vacancy or conflicting signals are insufficient evidence to suppress.
        if self.occupancy is not True:
            return Decision.ALLOW
        self._activity(now)
        return Decision.REDUNDANT if self.notified else Decision.ALLOW

    def record_handoff(self, session_started: float, now: float) -> None:
        """Record successful delivery-action handoff, not device receipt."""
        if (self._advance(now) and self.healthy and self.occupancy is True
                and self.started == session_started):
            self.notified = True
