import unittest
from custom_components.frigate_session_manager.journal import Journal, session_transition
from custom_components.frigate_session_manager.message_adapter import CameraState

class JournalTests(unittest.TestCase):
    def test_restore_and_retention(self):
        j = Journal(days=1, max_records=2)
        for t in (1, 2, 3):
            j.append({"at": t})
        self.assertEqual(j.export(3)["records"], [{"at": 2}, {"at": 3}])
        k = Journal(days=1)
        k.restore(j.export(3), 86404)
        self.assertEqual(k.export(86404)["records"], [])

    def test_byte_limit(self):
        j = Journal(max_bytes=40)
        j.append({"at": 1, "value": "x" * 100})
        self.assertEqual(j.export(1)["records"], [])

    def test_journal_records_transitions_not_message_volume(self):
        state = CameraState()
        previous = {}
        journal = Journal()
        def record(now, source="frigate/events"):
            row = session_transition(state, previous, "driveway", source, now, now)
            if row is not None:
                journal.append(row)

        state.session.set_health(True, 1)
        state.occupancy(True, 2)
        record(2)
        for now in range(3, 5003):
            record(now)
        self.assertEqual(len(journal.export(5003)["records"]), 1)
        state.session.record_handoff(state.session.started, 5003)
        record(5003)
        state.occupancy(False, 5004)
        record(5004)
        record(5124, "tick")
        state.session.set_health(False, 5125)
        record(5125)
        rows = journal.export(5125)["records"]
        self.assertEqual([r["classification"] for r in rows],
                         ["NEW_SESSION", "CONTINUE_SESSION", "CONTINUE_SESSION", "END_SESSION", "IDLE"])
        self.assertEqual([r["advice"] for r in rows],
                         ["allow", "redundant", "allow", "allow", "unknown"])
