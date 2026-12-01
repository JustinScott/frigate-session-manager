import unittest
from custom_components.frigate_session_manager.journal import Journal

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
