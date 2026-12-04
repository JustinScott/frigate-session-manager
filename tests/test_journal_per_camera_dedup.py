"""Ensure journal compaction preserves safety-relevant evidence."""
import unittest

from custom_components.frigate_session_manager.journal import Journal


def row(at, camera="driveway", classification="IDLE", advice="unknown", **extra):
    return {"at": at, "camera": camera, "source": "frigate/events",
            "classification": classification, "occupancy": False,
            "advice": advice, **extra}


class TestJournalDedup(unittest.TestCase):
    def test_interleaved_cameras_and_boundaries(self):
        journal = Journal()
        events = [row(1), row(2, "garage"), row(3),
                  row(4, classification="NEW_SESSION"),
                  row(5, classification="CONTINUE_SESSION"),
                  row(6, classification="CONTINUE_SESSION"),
                  row(7, classification="CONTINUE_SESSION", advice="redundant"),
                  row(8, classification="END_SESSION"), row(9)]
        self.assertEqual([journal.append(event) for event in events],
                         [True, True, False, True, True, False, True, True, True])
        self.assertEqual(len(journal.rows), 7)

    def test_restore_matches_live_append_and_retains_changes(self):
        events = [row(1), row(2, "garage"), row(3),
                  row(4, classification="CONTINUE_SESSION", accepted=False),
                  row(5, classification="CONTINUE_SESSION", accepted=True),
                  row(6, classification="END_SESSION"), row(7)]
        live = Journal()
        for event in events:
            live.append(event)
        restored = Journal()
        restored.restore({"records": events}, now=8)
        self.assertEqual(restored.export(8), live.export(8))
        self.assertEqual(restored.compacted_on_restore, 1)

    def test_seven_day_retention(self):
        journal = Journal()
        journal.append(row(1))
        journal.append(row(7 * 86400 + 2, classification="NEW_SESSION"))
        self.assertEqual(len(journal.rows), 1)


if __name__ == "__main__":
    unittest.main()
