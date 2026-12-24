import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.automation import check_python_syntax_and_run
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d); p = t / "m.py"; p.write_text("VAL=4\n"); tp = t / "t.py"; tp.write_text("import m; assert m.VAL==4\n")
            self.assertTrue(check_python_syntax_and_run(p, tp)["passed"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
