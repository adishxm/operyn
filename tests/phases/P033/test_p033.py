import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.packer import estimate_tokens, pack_context
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        items = [
            {"id": "hi", "priority": 10, "content": "critical decision"},
            {"id": "sec", "priority": 99, "content": "key=sk-abc123456789xyz"},
            {"id": "lo", "priority": 1, "content": "x" * 200},
        ]
        res = pack_context(items, max_tokens=10)
        self.assertEqual([p["id"] for p in res["packed"]], ["hi"])
        self.assertEqual(res["dropped"][0]["reason"], "SECRET_FILTERED")
        self.assertGreater(estimate_tokens("abcd"), 0)
        with self.assertRaises(ValueError): pack_context([], max_tokens=0)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
