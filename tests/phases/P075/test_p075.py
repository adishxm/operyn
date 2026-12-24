import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.workspaces import WorkspaceManager
class T(unittest.TestCase):
    def test_a(self):
        wm = WorkspaceManager(); self.assertFalse(wm.kernel_vm_isolated)
        p = wm.create("ws1"); self.assertTrue(p.is_dir())
        with self.assertRaises(PermissionError): wm.resolve("ws1", "../escape.txt")
        wm.destroy("ws1"); self.assertFalse(p.exists())
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
