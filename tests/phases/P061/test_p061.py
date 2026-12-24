import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.repo_import import validate_repo_source
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(validate_repo_source("https://github.com/adishxm/operyn.git", {"adishxm"})["repo"], "operyn")
        with self.assertRaises(PermissionError): validate_repo_source("http://github.com/adishxm/operyn", {"adishxm"})
        with self.assertRaises(PermissionError): validate_repo_source("https://github.com/evil/repo", {"adishxm"})
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
