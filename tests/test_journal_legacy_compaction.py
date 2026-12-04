"""Regression tests for compaction of legacy journal records."""
from custom_components.frigate_session_manager.journal import Journal


def test_restore_compacts_identical_legacy_continuations():
    rows = [
        {"at": 100.0, "camera": "driveway", "source": "frigate/events", "classification": "NEW_SESSION"},
        {"at": 101.0, "camera": "driveway", "source": "frigate/events", "classification": "CONTINUE_SESSION", "advice": "allow"},
        {"at": 102.0, "camera": "driveway", "source": "frigate/events", "classification": "CONTINUE_SESSION", "advice": "allow"},
        {"at": 103.0, "camera": "driveway", "source": "frigate/events", "classification": "CONTINUE_SESSION", "advice": "redundant"},
        {"at": 104.0, "camera": "driveway", "source": "frigate/events", "classification": "END_SESSION"},
    ]
    journal = Journal(days=36500)
    journal.restore({"records": rows}, 105.0)
    assert [r["at"] for r in journal.export(105.0)["records"]] == [100.0, 101.0, 103.0, 104.0]
    assert journal.compacted_on_restore == 1


def test_restore_preserves_different_sources_and_session_boundaries():
    rows = [
        {"at": 100.0, "camera": "garage", "source": "occupancy", "classification": "CONTINUE_SESSION"},
        {"at": 101.0, "camera": "garage", "source": "frigate/events", "classification": "CONTINUE_SESSION"},
        {"at": 102.0, "camera": "garage", "source": "frigate/events", "classification": "NEW_SESSION"},
        {"at": 103.0, "camera": "garage", "source": "frigate/events", "classification": "NEW_SESSION"},
    ]
    journal = Journal(days=36500)
    journal.restore({"records": rows}, 104.0)
    assert len(journal.export(104.0)["records"]) == 4
