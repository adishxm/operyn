import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.scheduler import schedule_parallel_wave
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        a = schedule_parallel_wave([{"id":"t1"},{"id":"t2"}], [{"id":"w1"},{"id":"w2"}])
        self.assertEqual({x["worker_id"] for x in a}, {"w1","w2"})
        with self.assertRaises(RuntimeError): schedule_parallel_wave([{"id":"t1","capability":"gpu"}], [{"id":"w1","capabilities":["general"]}])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
