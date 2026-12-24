import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.corrections import MemoryFactStore
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        ms = MemoryFactStore()
        ms.put("os", "Windows 11 Pro", 1)
        conf = ms.put("os", "Windows 11 Home", 2)
        self.assertEqual(conf["conflict_with"], "Windows 11 Pro")
        corr = ms.correct_by_user("os", "Windows 11 Home Single Language")
        self.assertEqual(corr["version"], 3)
        self.assertIsNone(corr["conflict_with"])
        with self.assertRaises(ValueError): ms.put("os", "old", 1)
        ms.mark_stale("os")
        self.assertTrue(ms.facts["os"]["stale"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
