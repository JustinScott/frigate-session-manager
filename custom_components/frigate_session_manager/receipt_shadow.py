"""Read-only Android notification receipt correlation for shadow diagnostics.

An attempt is observed only when an explicit event is emitted by the notification
script. Receipt events alone cannot establish that an attempt was made.
No decision from this module is used to suppress a notification.
"""
from dataclasses import dataclass, asdict
from time import time

MAX_ATTEMPTS = 20000
RETENTION = 14 * 86400
DEFAULT_TIMEOUT = 60.0

@dataclass
class Attempt:
    attempt_id: str
    tag: str
    camera: str
    session_id: str
    sent_at: float
    status: str = "pending"
    received_at: float | None = None
    submitted: bool = False
    submitted_at: float | None = None
    receipt_session: str = ""
    device_verified: bool | None = None
    stage: str = "unknown"

class ReceiptShadow:
    def __init__(self, timeout=DEFAULT_TIMEOUT):
        self.timeout = timeout
        self.attempts = {}
        self.unmatched = 0
        self.duplicates = 0
        self.discarded = 0
        self.wrong_device = 0
        self.expected_device = None
        self.started_at = time()
        self.last_seen = self.started_at
        self.gaps = []

    def observe_attempt(self, data, now=None):
        now = time() if now is None else now
        if not isinstance(data, dict):
            return False
        attempt_id, tag = (data.get(k) for k in ("attempt_id", "tag"))
        camera, session = data.get("camera", ""), data.get("session_id", "")
        if not all(isinstance(v, str) and v.strip() for v in (attempt_id, tag)):
            return False
        if attempt_id in self.attempts:
            return False
        stage = data.get("stage")
        self.attempts[attempt_id] = Attempt(attempt_id, tag, camera, session, now,
                                            stage=stage if stage in ("initial", "update") else "unknown")
        self.prune(now)
        return True

    def observe_submission(self, data, now=None):
        attempt = self.attempts.get(data.get("attempt_id")) if isinstance(data, dict) and isinstance(data.get("attempt_id"), str) else None
        if attempt is None or data.get("tag") != attempt.tag:
            return False
        attempt.submitted = True
        attempt.submitted_at = time() if now is None else now
        return True

    def observe_receipt(self, data, now=None):
        now = time() if now is None else now
        tag = data.get("tag") if isinstance(data, dict) else None
        attempt_id = data.get("receipt_attempt_id") if isinstance(data, dict) else None
        attempt = self.attempts.get(attempt_id) if isinstance(attempt_id, str) else None
        if attempt is None or tag != attempt.tag or data.get("confirmation") not in (True, "true"):
            self.unmatched += 1
            return False
        if self.expected_device is not None and (not self.expected_device or data.get("device_id") != self.expected_device):
            self.wrong_device += 1
            return False
        if attempt.received_at is not None:
            self.duplicates += 1
            return False
        attempt.received_at = now
        attempt.device_verified = True if self.expected_device is not None else None
        attempt.status = "confirmed_late" if now - attempt.sent_at >= self.timeout else "confirmed"
        return True

    def prune(self, now):
        for key in list(self.attempts):
            if self.attempts[key].sent_at < now - RETENTION:
                del self.attempts[key]
                self.discarded += 1
        while len(self.attempts) > MAX_ATTEMPTS:
            del self.attempts[next(iter(self.attempts))]
            self.discarded += 1

    def export(self, now):
        self.prune(now)
        return {"attempts": [asdict(a) for a in self.attempts.values()],
                "unmatched": self.unmatched, "duplicates": self.duplicates,
                "wrong_device": self.wrong_device, "discarded": self.discarded,
                "started_at": self.started_at, "last_seen": self.last_seen,
                "gaps": self.gaps}

    def restore(self, data, now):
        if not data:
            return
        for row in data.get("attempts", []):
            a = Attempt(**row)
            self.attempts[a.attempt_id] = a
        for key in ("unmatched", "duplicates", "wrong_device", "discarded", "started_at"):
            setattr(self, key, data.get(key, getattr(self, key)))
        self.gaps = (data.get("gaps", []) + [{"from": data.get("last_seen"), "to": now}])[-100:]
        self.last_seen = now
        self.prune(now)

    def snapshot(self, now=None):
        now = time() if now is None else now
        self.prune(now)
        counts = {"pending": 0, "timed_out": 0, "confirmed": 0, "confirmed_late": 0}
        for attempt in self.attempts.values():
            if attempt.status == "pending" and now - attempt.sent_at >= self.timeout:
                attempt.status = "timed_out"
            counts[attempt.status] += 1
        return {"counts": counts, "unmatched_receipts": self.unmatched,
                "duplicate_receipts": self.duplicates,
                "wrong_device": self.wrong_device, "discarded": self.discarded,
                "started_at": self.started_at, "last_seen": self.last_seen, "gaps": self.gaps,
                "device_validation_configured": self.expected_device is not None,
                "attempts": [
                    {"attempt_id": a.attempt_id, "submitted": a.submitted, "tag": a.tag, "camera": a.camera, "session_id": a.session_id,
                     "stage": a.stage, "status": a.status, "attempt_at": a.sent_at, "submitted_at": a.submitted_at,
                     "received_at": a.received_at, "device_verified": a.device_verified,
                     "receipt_session": a.receipt_session,
                     "latency_seconds": (
                         round(a.received_at - a.sent_at, 3) if a.received_at is not None else None)}
                    for a in self.attempts.values()
                ]}


def confirm_session(attempt, state, session_token, now):
    """Only a verified initial receipt for the current session grants advice."""
    if (attempt.stage != "initial" or attempt.device_verified is not True
            or attempt.received_at is None or not session_token
            or attempt.session_id != session_token or not state.reliable):
        return False
    session = state.session
    session.record_handoff(session.started, now)
    return session.notified
