import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.history import EventSourcedStore
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            s = EventSourcedStore(Path(d) / "h.db")
            self.assertEqual(s.append_message("p1", "user", "hello"), 1)
            s.append_task_event("t1", "STATUS_CHANGED", {"status": "RUNNING"})
            s.append_task_event("t1", "STATUS_CHANGED", {"status": "DONE"})
            self.assertEqual(s.replay_task_status("t1"), "DONE")
            s.save_checkpoint("cp1", "p1", {"step": 2})
            self.assertEqual(s.load_checkpoint("cp1")["step"], 2)
            with s.conn: s.conn.execute("UPDATE checkpoints SET state_json='{\"step\":9}' WHERE cp_id='cp1'")
            with self.assertRaises(ValueError): s.load_checkpoint("cp1")
            s.close()
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
