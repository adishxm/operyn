import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.streaming import DesktopStreamBroker
class T(unittest.TestCase):
    def test_a(self):
        b = DesktopStreamBroker(); b.push_frame("ws1", 1, 1280, 720)
        self.assertEqual(b.select("ws1")["seq"], 1)
        with self.assertRaises(KeyError): b.select("missing")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
