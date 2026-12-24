import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.ui_e2e import run_ui_contract_checks
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(run_ui_contract_checks(["chat","logs","approvals"], ["chat","approvals"])["status"], "UI_CONTRACT_PASS")
        with self.assertRaises(AssertionError): run_ui_contract_checks(["chat"], ["chat","approvals"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
