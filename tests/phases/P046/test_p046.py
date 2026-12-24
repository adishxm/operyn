import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.builder.requirements import draft_spec
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(draft_spec("Create add function with unit test")["status"], "SPEC_READY")
        self.assertEqual(draft_spec("Fix bug")["status"], "NEEDS_CLARIFICATION")
        self.assertTrue(draft_spec("Deploy web service now")["clarifying_questions"])
        with self.assertRaises(ValueError): draft_spec("  ")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
