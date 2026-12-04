"""Bounded, read-only pre-send comparison of notification candidates.

The production automation must emit a pre-lock event at the exact decision point.
No inference from asynchronous MQTT callback ordering is safe.
"""
from collections import deque
from time import time

CAMERAS = frozenset(("driveway", "garage", "front_door", "living_room",
                     "office", "backyard", "mom_s_room"))

class Comparison:
    def __init__(self, max_records=2000, days=30):
        self.rows = deque(maxlen=max_records)
        self.age = days * 86400

    def prune(self, now=None):
        cutoff = (time() if now is None else now) - self.age
        while self.rows and self.rows[0]["at"] < cutoff:
            self.rows.popleft()

    def restore(self, data):
        """Restore bounded comparison candidates after a restart."""
        for row in (data or {}).get("records", []):
            if (isinstance(row, dict)
                    and row.get("camera") in CAMERAS
                    and isinstance(row.get("review_id"), str)
                    and isinstance(row.get("at"), (int, float))
                    and type(row.get("locked")) is bool):
                self.rows.append(row.copy())
        self.prune()

    def export(self):
        self.prune()
        return {"records": list(self.rows)}

    def capture(self, data, advice, session_id):
        camera = data.get("camera")
        review = data.get("review_id")
        locked = data.get("locked")
        if camera not in CAMERAS or not isinstance(review, str) or not review or type(locked) is not bool:
            return False
        # A conservative hypothetical: unknown always sends. Only a verified
        # same-session redundant advice can prevent delivery.
        if advice not in ("allow", "redundant", "unknown"):
            advice = "unknown"
        self.prune()
        self.rows.append({
            "at": time(), "camera": camera, "review_id": review,
            "locked": locked, "advice": advice, "session_id": session_id,
            "old_shadow": data.get("old_shadow"),
            "baseline_would_send": not locked,
            "integration_would_send": advice != "redundant",
            "actual_attempt_seen": False,
            "actual_initial_attempts": 0,
            "actual_update_attempts": 0,
        })
        return True

    def attempt(self, data):
        camera = data.get("camera")
        review = data.get("notification_id") or data.get("tag")
        if not isinstance(review, str) or not review:
            return
        for row in reversed(self.rows):
            if row["camera"] == camera and row["review_id"] == review:
                row["actual_attempt_seen"] = True
                if data.get("stage") == "initial":
                    row["actual_initial_attempts"] += 1
                elif data.get("stage") == "update":
                    row["actual_update_attempts"] += 1
                break

    def snapshot(self, include_records=True):
        self.prune()
        rows = list(self.rows)
        baseline = sum(r["baseline_would_send"] for r in rows)
        proposed = sum(r["integration_would_send"] for r in rows)
        return {
            "count": len(rows),
            "existing_lock_blocks": sum(r["locked"] for r in rows),
            "baseline_would_send": baseline,
            "integration_would_send": proposed,
            "reduction_percent": round(100 * (baseline - proposed) / baseline, 2) if baseline else None,
            "window_start": rows[0]["at"] if rows else None,
            "window_end": rows[-1]["at"] if rows else None,
            "actual_initial_attempts": sum(r["actual_initial_attempts"] for r in rows),
            "actual_update_attempts": sum(r["actual_update_attempts"] for r in rows),
            "actual_attempts_matched": sum(r["actual_attempt_seen"] for r in rows),
            "incremental_suppressions": sum(r["baseline_would_send"] and not r["integration_would_send"] for r in rows),
            "additional_sends": sum(not r["baseline_would_send"] and r["integration_would_send"] for r in rows),
            "disagreements": sum(r["baseline_would_send"] != r["integration_would_send"] for r in rows),
            **({"records": rows} if include_records else {}),
        }
