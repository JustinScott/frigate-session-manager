"""Read-only Android notification receipt correlation for shadow diagnostics.

An attempt is observed only when an explicit event is emitted by the notification
script. Receipt events alone cannot establish that an attempt was made.
No decision from this module is used to suppress a notification.
"""
from dataclasses import dataclass
from time import time

MAX_ATTEMPTS = 500
DEFAULT_TIMEOUT = 60.0

@dataclass
class Attempt:
    tag: str
    camera: str
    session_id: str
    sent_at: float
    status: str = "pending"
    received_at: float | None = None

class ReceiptShadow:
    def __init__(self, timeout=DEFAULT_TIMEOUT):
        self.timeout = timeout
        self.attempts = {}
        self.unmatched = 0
        self.duplicates = 0

    def observe_attempt(self, data, now=None):
        now = time() if now is None else now
        if not isinstance(data, dict):
            return False
        tag, camera, session = (data.get(k) for k in ("tag", "camera", "session_id"))
        if not all(isinstance(v, str) and v.strip() for v in (tag, camera, session)):
            return False
        if tag in self.attempts:
            return False
        self.attempts[tag] = Attempt(tag, camera, session, now)
        if len(self.attempts) > MAX_ATTEMPTS:
            oldest = next(iter(self.attempts))
            del self.attempts[oldest]
        return True

    def observe_receipt(self, data, now=None):
        now = time() if now is None else now
        tag = data.get("tag") if isinstance(data, dict) else None
        attempt = self.attempts.get(tag) if isinstance(tag, str) else None
        if attempt is None:
            self.unmatched += 1
            return False
        if attempt.received_at is not None:
            self.duplicates += 1
            return False
        attempt.received_at = now
        attempt.status = "confirmed_late" if now - attempt.sent_at > self.timeout else "confirmed"
        return True

    def snapshot(self, now=None):
        now = time() if now is None else now
        counts = {"pending": 0, "timed_out": 0, "confirmed": 0, "confirmed_late": 0}
        for attempt in self.attempts.values():
            if attempt.status == "pending" and now - attempt.sent_at >= self.timeout:
                attempt.status = "timed_out"
            counts[attempt.status] += 1
        return {"counts": counts, "unmatched_receipts": self.unmatched,
                "duplicate_receipts": self.duplicates,
                "attempts": [
                    {"tag": a.tag, "camera": a.camera, "session_id": a.session_id,
                     "status": a.status, "latency_seconds": (
                         round(a.received_at - a.sent_at, 3) if a.received_at is not None else None)}
                    for a in self.attempts.values()
                ]}
