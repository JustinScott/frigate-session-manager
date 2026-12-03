"""Transport and occupancy reliability, independent of physical camera health."""
from .message_adapter import CameraState
from .session import CameraSession


class Reliability:
    def __init__(self, manager, cameras):
        self.manager = manager
        self.occupancy = dict.fromkeys(cameras)
        self.connected = False
        self.availability = "unknown"
        self.reasons = {}

    def reconcile(self, now):
        transitions = []
        for camera, occupied in self.occupancy.items():
            state = self.manager.camera(camera)
            reason = ("mqtt_disconnected" if not self.connected else
                      "frigate_not_online" if self.availability != "online" else
                      "occupancy_unknown" if occupied is None else "ready")
            old = self.reasons.get(camera)
            if reason == "ready" and old == "ready" and not (state.reliable and state.session.healthy):
                reason = "engine_fault"
            if old == "engine_fault" and reason == "ready":
                reason = "engine_fault"
            if reason != old:
                # Never carry suppression eligibility or track history across a gap.
                state = CameraState(session=CameraSession(timeout=self.manager.timeout))
                self.manager.cameras[camera] = state
                state.session.set_health(reason == "ready", now)
                self.reasons[camera] = reason
                transitions.append((camera, reason))
            state.occupancy(occupied, now)
        return transitions

    def connection(self, connected, now):
        if self.connected != connected:
            self.availability = "unknown"
        self.connected = connected
        return self.reconcile(now)

    def frigate(self, availability, now):
        self.availability = availability if self.connected else "unknown"
        return self.reconcile(now)

    def observe(self, camera, occupied, now):
        self.occupancy[camera] = occupied
        return self.reconcile(now)
