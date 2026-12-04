"""Behavioral tests for comparison persistence and matching."""
from custom_components.frigate_session_manager.comparison import Comparison


def test_comparison_restores_and_matches_notification_tag():
    before = Comparison()
    assert before.capture({"camera": "driveway", "review_id": "review-123", "locked": False}, "allow", "session-1")
    restored = Comparison()
    restored.restore(before.export())
    restored.attempt({"camera": "driveway", "tag": "review-123", "stage": "initial"})
    summary = restored.snapshot(include_records=False)
    assert summary["count"] == 1
    assert summary["actual_attempts_matched"] == 1
    assert summary["actual_initial_attempts"] == 1


def test_comparison_restore_is_bounded():
    original = Comparison(max_records=10)
    for i in range(10):
        assert original.capture({"camera": "driveway", "review_id": str(i), "locked": False}, "allow", "s")
    restored = Comparison(max_records=3)
    restored.restore(original.export())
    assert [r["review_id"] for r in restored.rows] == ["7", "8", "9"]
