import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.compactor import compact_history
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        recs = [{"id": "d1", "content": "No fake PASS", "critical": True}] + [{"id": f"m{i}", "content": f"msg {i}"} for i in range(6)]
        c = compact_history(recs, max_recent=2)
        self.assertEqual([x["id"] for x in c["critical_facts"]], ["d1"])
        self.assertEqual([x["id"] for x in c["recent"]], ["m4", "m5"])
        self.assertEqual(c["compacted_count"], 4)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
