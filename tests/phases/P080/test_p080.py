import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.takeover import ControlHandoff
class T(unittest.TestCase):
    def test_a(self):
        c = ControlHandoff(); c.assert_agent_may_act(); c.manual_takeover()
        with self.assertRaises(PermissionError): c.assert_agent_may_act()
        with self.assertRaises(PermissionError): c.return_control_to_agent(False)
        c.return_control_to_agent(True); c.assert_agent_may_act()
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
