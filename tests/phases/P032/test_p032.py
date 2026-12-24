import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.retrieval import extract_symbols_and_imports, retrieve_related
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "mod.py").write_text("import json\nclass KernelGate:\n    pass\n", encoding="utf-8")
            (t / "use.py").write_text("from mod import KernelGate\n", encoding="utf-8")
            info = extract_symbols_and_imports(t / "mod.py")
            self.assertIn("KernelGate", info["symbols"])
            self.assertIn("json", info["imports"])
            self.assertEqual(retrieve_related(t, "KernelGate"), ["mod.py"])
            self.assertEqual(retrieve_related(t, "mod"), ["use.py"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
