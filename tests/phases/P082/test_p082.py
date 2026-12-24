"""P082 crash, cancellation & sandbox isolation acceptance (batch B3)."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.workspaces import WorkspaceManager
from operyn.runtime.takeover import ControlHandoff
from operyn.runtime.egress import check_egress
from operyn.runtime.quotas import WorkspaceQuota
class T(unittest.TestCase):
    def test_a(self):
        wm = WorkspaceManager(); p = wm.create("acc")
        with self.assertRaises(PermissionError): wm.resolve("acc", "../../host.txt")
        ch = ControlHandoff(); ch.manual_takeover()
        with self.assertRaises(PermissionError): ch.assert_agent_may_act()
        with self.assertRaises(PermissionError): check_egress("evil", set(), offline_mode=True)
        with self.assertRaises(PermissionError): WorkspaceQuota(1, 256, 128, 30).enforce(2, 256, 128, 30)
        wm.destroy("acc"); self.assertFalse(p.exists())
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
