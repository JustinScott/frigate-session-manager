"""Bounded shadow diagnostic journal."""
from collections import deque
import json

class Journal:
    def __init__(self, days=7, max_bytes=50_000_000, max_records=100_000):
        self.age = days * 86400
        self.max_bytes = max_bytes
        self.max_records = max_records
        self.rows = deque()
        self.size = 0
        self.compacted_on_restore = 0
        self.skipped_on_append = 0
        self._last_by_camera = {}

    @staticmethod
    def _signature(row):
        return {key: value for key, value in row.items() if key != "at"}

    def append(self, row):
        """Skip unchanged idle/continuation observations, even across cameras."""
        camera = row.get("camera")
        classification = row.get("classification")
        signature = self._signature(row)
        if (camera is not None
                and classification in ("IDLE", "CONTINUE_SESSION")
                and self._last_by_camera.get(camera) == signature):
            self.skipped_on_append += 1
            return False
        if camera is not None:
            self._last_by_camera[camera] = signature
        size = len(json.dumps(row, ensure_ascii=True).encode()) + 2
        self.rows.append((row, size))
        self.size += size
        self.prune(row["at"])
        return True

    def prune(self, now):
        while self.rows and (self.rows[0][0]["at"] < now - self.age
                             or self.size > self.max_bytes
                             or len(self.rows) > self.max_records):
            _, size = self.rows.popleft()
            self.size -= size

    def export(self, now):
        self.prune(now)
        return {"records": [row for row, _ in self.rows]}

    def restore(self, data, now):
        """Compact legacy duplicate observations without dropping state changes.

        Older releases wrote repeated CONTINUE_SESSION observations for the
        same camera, source and state. Retain the first occurrence of each
        consecutive run, and retain every decision, health or session change.
        """
        for row in (data or {}).get("records", []):
            if not isinstance(row, dict) or not isinstance(row.get("at"), (int, float)):
                continue
            if not self.append(row):
                self.compacted_on_restore += 1
        self.prune(now)


def session_transition(state, previous, camera, source, now, at, **details):
    """Return a journal row only when observable session state changes."""
    session = state.session
    session.tick(now)
    started = session.started
    prior = previous.get(camera)
    old = prior[0] if prior is not None else None
    advice = state.advise(now).value
    current = (started, session.occupancy, session.healthy, advice)
    if current == prior:
        return
    classification = ("NEW_SESSION" if started is not None and started != old
                      else "CONTINUE_SESSION" if started is not None
                      else "END_SESSION" if old is not None else "IDLE")
    previous[camera] = current
    return {"at": at, "camera": camera, "source": source,
                    "classification": classification, "occupancy": session.occupancy,
                    **details, "healthy": session.healthy, "advice": advice,
                    "session_started": started}
