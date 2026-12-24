import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.schema import ConversationRecord, SpecRecord, TaskStateRecord
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        ConversationRecord("m1", "p1", "user", "hi", "ui", 0).validate()
        SpecRecord("s1", "p1", 1, "Spec", ["A1"]).validate()
        t = TaskStateRecord("t1", "p1", "Run", "READY", "w1")
        self.assertEqual(len(t.canonical_hash()), 64)
        with self.assertRaises(ValueError): ConversationRecord("m2", "p1", "bad", "x", "ui", 0).validate()
        with self.assertRaises(ValueError): TaskStateRecord("t2", "p1", "Self", "READY", "w1", ["t2"]).validate()
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
