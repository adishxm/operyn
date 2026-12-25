import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.streaming import DesktopStreamBroker

class T(unittest.TestCase):
    def test_a_metadata_compat(self):
        b = DesktopStreamBroker()
        b.push_frame("ws1", 1, 1280, 720)
        self.assertEqual(b.select("ws1")["seq"], 1)
        with self.assertRaises(KeyError):
            b.select("missing")

    def test_b_encoded_frames_bounded_and_disconnect_clear(self):
        b = DesktopStreamBroker(max_frames_per_ws=2)
        f1 = b.push_encoded_frame("ws1", b"\xff\xd8\xff\xe0one", 1024, 640, latency_ms=11.5)
        f2 = b.push_encoded_frame("ws1", b"\xff\xd8\xff\xe0two", 1024, 640, latency_ms=12.0)
        f3 = b.push_encoded_frame("ws1", b"\xff\xd8\xff\xe0three", 1024, 640, latency_ms=9.0)
        self.assertNotEqual(f1.sha256, f2.sha256)
        stats = b.stream_stats("ws1")
        self.assertTrue(stats["live"])
        self.assertEqual(stats["seq"], 3)
        self.assertEqual(stats["buffered"], 2)
        self.assertEqual(stats["dropped"], 1)
        self.assertEqual(b.latest_frame("ws1").sha256, f3.sha256)
        b.clear("ws1")
        self.assertFalse(b.stream_stats("ws1")["live"])

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
