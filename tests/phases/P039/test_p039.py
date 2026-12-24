import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.local import LocalModelRegistry
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        reg = LocalModelRegistry()
        reg.register("small-3b", 2500, True, cpu_fallback=True)
        reg.register("huge-70b", 48000, True, cpu_fallback=False)
        self.assertEqual(reg.compatible_for_vram(5800, require_tools=True), ["small-3b"])
        with self.assertRaises(KeyError): reg.make_fixture_adapter("missing")
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)
